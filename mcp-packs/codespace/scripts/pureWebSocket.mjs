import crypto from 'node:crypto';
import { EventEmitter } from 'node:events';

const WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';
const DEFAULT_MAX_PAYLOAD = 128 * 1024 * 1024; // 128 MB for mega-repo blueprints

function encodeFrame(opcode, payloadBuf) {
  const payload = Buffer.isBuffer(payloadBuf)
    ? payloadBuf
    : Buffer.from(payloadBuf || '', 'utf8');
  const len = payload.length;
  let header;

  if (len < 126) {
    header = Buffer.allocUnsafe(2);
    header[0] = 0x80 | opcode;
    header[1] = len;
  } else if (len <= 0xffff) {
    header = Buffer.allocUnsafe(4);
    header[0] = 0x80 | opcode;
    header[1] = 126;
    header.writeUInt16BE(len, 2);
  } else {
    header = Buffer.allocUnsafe(10);
    header[0] = 0x80 | opcode;
    header[1] = 127;
    header.writeBigUInt64BE(BigInt(len), 2);
  }

  return len === 0 ? header : Buffer.concat([header, payload]);
}

function encodeCloseFrame(code = 1000, reason = '') {
  const reasonBuf = reason ? Buffer.from(String(reason), 'utf8') : Buffer.alloc(0);
  const body = Buffer.allocUnsafe(2 + reasonBuf.length);
  body.writeUInt16BE(code, 0);
  if (reasonBuf.length > 0) reasonBuf.copy(body, 2);
  return encodeFrame(0x8, body);
}

/**
 * Minimal pure-Node RFC 6455 WebSocket implementation (zero external dependencies).
 * Matches the subset of the `ws` API used by CodeSpace's Companion Bridge.
 */
export class PureWebSocket extends EventEmitter {
  static OPEN = 1;
  static CLOSED = 3;

  constructor(socket, { maxPayload = DEFAULT_MAX_PAYLOAD } = {}) {
    super();
    this.socket = socket;
    this.maxPayload = maxPayload;
    this.readyState = PureWebSocket.OPEN;
    this._buffer = Buffer.alloc(0);
    this._fragOpcode = null;
    this._fragChunks = [];
    this._fragBytes = 0;
    this._closeSent = false;
    this._closedEmitted = false;

    socket.setNoDelay(true);
    socket.on('data', (chunk) => this._onData(chunk));
    socket.on('error', (err) => {
      if (this.listenerCount('error') > 0) {
        this.emit('error', err);
      }
      this._finalizeClose(1006, '');
    });
    socket.on('close', () => {
      this._finalizeClose(1006, '');
    });
    socket.on('end', () => {
      this._finalizeClose(1006, '');
    });
  }

  send(data) {
    if (this.readyState !== PureWebSocket.OPEN || this.socket.destroyed) return;
    const isBuf = Buffer.isBuffer(data);
    const frame = encodeFrame(isBuf ? 0x2 : 0x1, data);
    this.socket.write(frame);
  }

  ping(data = Buffer.alloc(0)) {
    if (this.readyState !== PureWebSocket.OPEN || this.socket.destroyed) return;
    this.socket.write(encodeFrame(0x9, data));
  }

  close(code = 1000, reason = '') {
    if (this.readyState === PureWebSocket.CLOSED) return;
    if (!this._closeSent && !this.socket.destroyed) {
      this._closeSent = true;
      try {
        this.socket.write(encodeCloseFrame(code, reason));
      } catch {
        // Ignore write errors during teardown
      }
    }
    this.readyState = PureWebSocket.CLOSED;
    try {
      this.socket.end();
    } catch {
      this.socket.destroy();
    }
    this._finalizeClose(code, reason);
  }

  _finalizeClose(code, reason) {
    this.readyState = PureWebSocket.CLOSED;
    this._buffer = Buffer.alloc(0);
    this._fragChunks = [];
    this._fragBytes = 0;
    this._fragOpcode = null;
    if (!this._closedEmitted) {
      this._closedEmitted = true;
      this.emit('close', code, reason);
    }
  }

  _feedInitialHead(head) {
    if (head && head.length > 0) {
      this._onData(head);
    }
  }

  _onData(chunk) {
    if (this.readyState !== PureWebSocket.OPEN) return;
    this._buffer = this._buffer.length === 0 ? chunk : Buffer.concat([this._buffer, chunk]);

    while (this._buffer.length >= 2 && this.readyState === PureWebSocket.OPEN) {
      const b0 = this._buffer[0];
      const b1 = this._buffer[1];
      const fin = (b0 & 0x80) !== 0;
      const opcode = b0 & 0x0f;
      const masked = (b1 & 0x80) !== 0;
      let payloadLen = b1 & 0x7f;
      let offset = 2;

      if (!masked) {
        this.close(1002, 'Client frames must be masked');
        return;
      }

      if (payloadLen === 126) {
        if (this._buffer.length < 4) return;
        payloadLen = this._buffer.readUInt16BE(2);
        offset = 4;
      } else if (payloadLen === 127) {
        if (this._buffer.length < 10) return;
        const bigLen = this._buffer.readBigUInt64BE(2);
        if (bigLen > BigInt(this.maxPayload)) {
          this.close(1009, 'Message too large');
          return;
        }
        payloadLen = Number(bigLen);
        offset = 10;
      } else if (payloadLen > this.maxPayload) {
        this.close(1009, 'Message too large');
        return;
      }

      const frameTotal = offset + 4 + payloadLen;
      if (this._buffer.length < frameTotal) return;

      const mask = this._buffer.subarray(offset, offset + 4);
      const maskedPayload = this._buffer.subarray(offset + 4, frameTotal);
      const payload = Buffer.allocUnsafe(payloadLen);
      for (let i = 0; i < payloadLen; i++) {
        payload[i] = maskedPayload[i] ^ mask[i & 3];
      }

      this._buffer =
        frameTotal === this._buffer.length
          ? Buffer.alloc(0)
          : this._buffer.subarray(frameTotal);

      // Control frames (may appear interleaved inside fragmented messages)
      if (opcode === 0x8) {
        const closeCode = payload.length >= 2 ? payload.readUInt16BE(0) : 1000;
        const closeReason = payload.length > 2 ? payload.subarray(2).toString('utf8') : '';
        this.close(closeCode, closeReason);
        return;
      }
      if (opcode === 0x9) {
        if (!this.socket.destroyed) {
          this.socket.write(encodeFrame(0xa, payload));
        }
        continue;
      }
      if (opcode === 0xa) {
        this.emit('pong', payload);
        continue;
      }

      // Data frames (text / binary / continuation)
      if (opcode === 0x0) {
        if (this._fragOpcode === null) {
          this.close(1002, 'Unexpected continuation frame');
          return;
        }
        this._fragBytes += payload.length;
        if (this._fragBytes > this.maxPayload) {
          this.close(1009, 'Fragmented message too large');
          return;
        }
        this._fragChunks.push(payload);
        if (fin) {
          const full = Buffer.concat(this._fragChunks, this._fragBytes);
          const isBinary = this._fragOpcode === 0x2;
          this._fragOpcode = null;
          this._fragChunks = [];
          this._fragBytes = 0;
          this.emit('message', full, isBinary);
        }
      } else if (opcode === 0x1 || opcode === 0x2) {
        if (!fin) {
          if (this._fragOpcode !== null) {
            this.close(1002, 'Overlapping fragmented message');
            return;
          }
          this._fragOpcode = opcode;
          this._fragChunks = [payload];
          this._fragBytes = payload.length;
        } else {
          this.emit('message', payload, opcode === 0x2);
        }
      } else {
        this.close(1002, `Unsupported opcode: ${opcode}`);
        return;
      }
    }
  }
}

/**
 * Pure-Node RFC 6455 WebSocketServer (noServer upgrade mode).
 */
export class PureWebSocketServer extends EventEmitter {
  constructor({ maxPayload = DEFAULT_MAX_PAYLOAD } = {}) {
    super();
    this.maxPayload = maxPayload;
    this.clients = new Set();
  }

  handleUpgrade(req, socket, head, callback) {
    const upgradeHeader = String(req.headers.upgrade || '').toLowerCase();
    const key = req.headers['sec-websocket-key'];
    const version = String(req.headers['sec-websocket-version'] || '');

    if (upgradeHeader !== 'websocket' || typeof key !== 'string' || !key.trim() || version !== '13') {
      socket.write('HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n');
      socket.destroy();
      return;
    }

    const acceptKey = crypto
      .createHash('sha1')
      .update(`${key.trim()}${WS_GUID}`, 'utf8')
      .digest('base64');

    socket.write(
      [
        'HTTP/1.1 101 Switching Protocols',
        'Upgrade: websocket',
        'Connection: Upgrade',
        `Sec-WebSocket-Accept: ${acceptKey}`,
        '',
        '',
      ].join('\r\n')
    );

    const ws = new PureWebSocket(socket, { maxPayload: this.maxPayload });
    this.clients.add(ws);
    ws.on('close', () => {
      this.clients.delete(ws);
    });

    if (typeof callback === 'function') {
      callback(ws, req);
    }
    if (head && head.length > 0) {
      ws._feedInitialHead(head);
    }
  }
}
