import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { PureWebSocket as WebSocket, PureWebSocketServer as WebSocketServer } from './pureWebSocket.mjs';
import {
  clearGhostProposals,
  getGhostDir,
  getGhostFilePath,
  loadGhostDiffs,
  setGhostDecision,
} from './ghostDiffStore.mjs';
import {
  clearOverlayAnnotations,
  getOverlayDir,
  getOverlayFilePath,
  loadOverlayWithStaleness,
} from './overlayStore.mjs';
import { scanRepository } from './scan-repo.mjs';
import { buildMicroAnatomy } from './scanners/microAnatomy.mjs';

const HOST = '127.0.0.1';
const SCHEMA_VERSION = '2050.4';
const ALLOWED_ORIGIN_RE = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i;
const ANSI_ESCAPE_RE = /\x1B\[[0-?]*[ -/]*[@-~]/g;
const ALLOWLISTED_COMMANDS = new Set(['tsc', 'build', 'scan', 'test']);
const BLOCKED_SEGMENTS = new Set([
  '.git',
  'node_modules',
  'dist',
  'dist-portable',
  'build',
  '.vite',
  'bin',
  'obj',
  '.idea',
  '.vscode',
  '_archive',
  '.archive',
  'testresults',
  'packages',
  'binaries',
  'intermediate',
  'saved',
  'deriveddatacache',
  '.ruff_cache',
  '__pycache__',
  '.venv',
  'venv',
  'worktrees',
  '.worktrees',
  'target',
  '.turbo',
  '.cache',
  '.vitest',
  '.generated',
  'vendor',
  'third_party',
]);
const WATCH_SOURCE_EXTS = new Set([
  '.ts',
  '.tsx',
  '.mts',
  '.cts',
  '.js',
  '.jsx',
  '.mjs',
  '.cjs',
  '.cs',
  '.cpp',
  '.cc',
  '.cxx',
  '.h',
  '.hpp',
  '.hh',
  '.inl',
  '.ps1',
  '.psm1',
  '.py',
  '.rs',
]);
const EDITABLE_EXTS = new Set([
  '.ts',
  '.tsx',
  '.mts',
  '.cts',
  '.js',
  '.jsx',
  '.mjs',
  '.cjs',
  '.cs',
  '.cpp',
  '.cc',
  '.cxx',
  '.h',
  '.hpp',
  '.hh',
  '.inl',
  '.ps1',
  '.psm1',
  '.py',
  '.rs',
  '.json',
  '.css',
  '.md',
]);
const MAX_READ_BYTES = 1024 * 1024;
const MAX_WRITE_BYTES = 1024 * 1024;
const MARKDOWN_EXTS = new Set(['.md', '.mdx', '.markdown']);
const CMD_TIMEOUT_MS = 120_000;
const DEBOUNCE_MS = 250;

function parseArgs(argv) {
  let port = Number(process.env.CODESPACE_COMPANION_PORT) || 5179;
  let root = process.env.CODESPACE_TARGET_DIR || process.cwd();
  let token = process.env.CODESPACE_COMPANION_TOKEN || '';
  let uiDir = process.env.CODESPACE_UI_DIR || '';
  let hostTools = false;
  let excludeTests = false;

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--port' && argv[i + 1]) {
      const parsed = Number(argv[++i]);
      if (Number.isInteger(parsed) && parsed > 0 && parsed < 65536) {
        port = parsed;
      }
    } else if ((arg === '--root' || arg === '--dir') && argv[i + 1]) {
      root = argv[++i];
    } else if (arg === '--token' && argv[i + 1]) {
      token = argv[++i];
    } else if (arg === '--ui-dir' && argv[i + 1]) {
      uiDir = argv[++i];
    } else if (arg === '--no-tests') {
      excludeTests = true;
    } else if (arg === '--host-tools') {
      hostTools = true;
    } else if (arg.startsWith('--host-tools=')) {
      const val = arg.slice('--host-tools='.length).trim();
      hostTools = val ? val.split(',').map((s) => s.trim()).filter(Boolean) : true;
    } else if (!arg.startsWith('--')) {
      root = arg;
    }
  }

  return { port, root, token, uiDir, hostTools, excludeTests };
}

const STATIC_MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.wasm': 'application/wasm',
  '.txt': 'text/plain; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
};

function resolveUiDistDir(explicitUiDir) {
  const candidates = explicitUiDir
    ? [path.resolve(explicitUiDir)]
    : [path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'dist')];
  for (const dir of candidates) {
    if (fs.existsSync(path.join(dir, 'index.html'))) {
      try {
        return fs.realpathSync(dir);
      } catch {
        return dir;
      }
    }
  }
  return null;
}

function tryServeStaticUi(req, res, pathname, uiDistReal) {
  if (!uiDistReal || (req.method !== 'GET' && req.method !== 'HEAD')) {
    return false;
  }
  if (pathname.includes('\0')) {
    res.writeHead(400, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Bad request');
    return true;
  }

  let decodedPath;
  try {
    decodedPath = decodeURIComponent(pathname);
  } catch {
    res.writeHead(400, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Bad encoding');
    return true;
  }

  const normalized = decodedPath.replace(/\\/g, '/');
  if (normalized.split('/').some((seg) => seg === '..')) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Forbidden');
    return true;
  }

  const rel = normalized === '/' ? 'index.html' : normalized.replace(/^\/+/, '');
  let candidate = path.resolve(uiDistReal, rel);
  const relCheck = path.relative(uiDistReal, candidate);
  if (relCheck.startsWith('..') || path.isAbsolute(relCheck)) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Forbidden');
    return true;
  }

  if (!fs.existsSync(candidate) || !fs.statSync(candidate).isFile()) {
    if (path.extname(rel) || rel.startsWith('assets/')) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end('Not found');
      return true;
    }
    candidate = path.join(uiDistReal, 'index.html');
  }

  let realTarget;
  try {
    realTarget = fs.realpathSync(candidate);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Not found');
    return true;
  }
  const realRel = path.relative(uiDistReal, realTarget);
  if (realRel.startsWith('..') || path.isAbsolute(realRel)) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('Forbidden');
    return true;
  }

  const ext = path.extname(realTarget).toLowerCase();
  const mime = STATIC_MIME_TYPES[ext] || 'application/octet-stream';
  const body = fs.readFileSync(realTarget);
  const headers = {
    'Content-Type': mime,
    'Content-Length': body.length,
    'Cache-Control': rel.startsWith('assets/') ? 'public, max-age=31536000, immutable' : 'no-cache',
  };
  res.writeHead(200, headers);
  if (req.method === 'HEAD') {
    res.end();
  } else {
    res.end(body);
  }
  return true;
}

function stripAnsi(text) {
  return text.replace(ANSI_ESCAPE_RE, '');
}

function tokensEqual(expected, provided) {
  if (!expected) return true;
  if (typeof provided !== 'string' || !provided) return false;
  const a = Buffer.from(expected, 'utf8');
  const b = Buffer.from(provided, 'utf8');
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

function toPosix(p) {
  return p.split(path.sep).join('/');
}

function readPackageJson(repoRootReal) {
  const pkgPath = path.join(repoRootReal, 'package.json');
  if (!fs.existsSync(pkgPath)) return null;
  try {
    return JSON.parse(fs.readFileSync(pkgPath, 'utf8'));
  } catch {
    return null;
  }
}

function buildCommandCapabilities(repoRootReal, npmCliJs) {
  const pkg = readPackageJson(repoRootReal);
  const scripts = (pkg && pkg.scripts) || {};
  const tscBin = path.join(repoRootReal, 'node_modules', 'typescript', 'bin', 'tsc');
  const hasTsc = fs.existsSync(tscBin);
  const hasNpm = fs.existsSync(npmCliJs);
  const hasBuild = Boolean(scripts.build) && hasNpm;
  const hasTest = Boolean(scripts.test) && hasNpm;

  return {
    tsc: {
      configured: hasTsc,
      label: hasTsc ? 'tsc --noEmit' : 'tsc (not installed)',
    },
    build: {
      configured: hasBuild,
      label: hasBuild ? 'npm run build' : 'build (no script)',
    },
    scan: {
      configured: true,
      label: 'scan-repo.mjs',
    },
    test: {
      configured: hasTest,
      label: hasTest ? 'npm run test' : 'test (not configured)',
    },
  };
}

function isBlockedPathSegment(relPosix) {
  const segments = relPosix.split('/').filter(Boolean);
  for (const seg of segments) {
    const lower = seg.toLowerCase();
    if (BLOCKED_SEGMENTS.has(lower)) return true;
    if (lower === '.env' || lower.startsWith('.env.')) return true;
  }
  return false;
}

function isPathInsideRoot(rootReal, candidateReal) {
  const rel = path.relative(rootReal, candidateReal);
  return Boolean(rel) && !path.isAbsolute(rel) && !rel.startsWith('..');
}

export function resolveSafeRepoPath(repoRootReal, relPath, { requireEditableExt = false } = {}) {
  if (typeof relPath !== 'string') {
    throw new Error('Invalid filePath: expected string.');
  }
  const trimmed = relPath.trim();
  if (!trimmed) {
    throw new Error('Invalid filePath: empty path.');
  }
  if (trimmed.includes('\0')) {
    throw new Error('Invalid filePath: null byte rejected.');
  }
  if (path.isAbsolute(trimmed) || /^[a-zA-Z]:/.test(trimmed) || /^\\\\/.test(trimmed)) {
    throw new Error('Invalid filePath: absolute paths are forbidden.');
  }

  const normalizedPosix = trimmed.replace(/\\/g, '/');
  if (normalizedPosix.startsWith('/') || isBlockedPathSegment(normalizedPosix)) {
    throw new Error(`Access denied for protected path: ${relPath}`);
  }

  const abs = path.resolve(repoRootReal, normalizedPosix);
  if (!isPathInsideRoot(repoRootReal, abs)) {
    throw new Error('Path traversal outside repository root is forbidden.');
  }

  if (!fs.existsSync(abs)) {
    throw new Error(`File not found: ${normalizedPosix}`);
  }
  const stat = fs.statSync(abs);
  if (!stat.isFile()) {
    throw new Error(`Target is not a regular file: ${normalizedPosix}`);
  }

  const realAbs = fs.realpathSync(abs);
  if (!isPathInsideRoot(repoRootReal, realAbs)) {
    throw new Error('Symlink traversal outside repository root is forbidden.');
  }

  const safeRelPosix = toPosix(path.relative(repoRootReal, realAbs));
  if (isBlockedPathSegment(safeRelPosix)) {
    throw new Error(`Access denied for protected path: ${safeRelPosix}`);
  }

  if (requireEditableExt) {
    const ext = path.extname(safeRelPosix).toLowerCase();
    if (!EDITABLE_EXTS.has(ext)) {
      throw new Error(`Editing extension "${ext || '(none)'}" is not allowed.`);
    }
  }

  return { abs: realAbs, relPosix: safeRelPosix, stat };
}

/**
 * Safely read a UTF-8 file inside `repoRootReal` with path/symlink/size guards.
 */
export function readSafeRepoFile(repoRootReal, relPath, { maxBytes = MAX_READ_BYTES } = {}) {
  const safe = resolveSafeRepoPath(repoRootReal, relPath);
  if (safe.stat.size > maxBytes) {
    throw new Error(`File exceeds max preview size (${Math.round(maxBytes / 1024)} KB).`);
  }
  const content = fs.readFileSync(safe.abs, 'utf8');
  return { abs: safe.abs, filePath: safe.relPosix, content, mtimeMs: safe.stat.mtimeMs };
}

/**
 * Safely write a UTF-8 file inside `repoRootReal` (editable extensions, size & jail guards).
 */
export function writeSafeRepoFile(repoRootReal, relPath, content, { maxBytes = MAX_WRITE_BYTES } = {}) {
  if (typeof content !== 'string') {
    throw new Error('Invalid content: expected string.');
  }
  const bytes = Buffer.byteLength(content, 'utf8');
  if (bytes > maxBytes) {
    throw new Error(`File exceeds max writable size (${maxBytes} bytes).`);
  }
  const safe = resolveSafeRepoPath(repoRootReal, relPath, { requireEditableExt: true });
  fs.writeFileSync(safe.abs, content, 'utf8');
  const nextStat = fs.statSync(safe.abs);
  return { abs: safe.abs, filePath: safe.relPosix, bytes, mtimeMs: nextStat.mtimeMs };
}

/**
 * Safely walk a repository root into a bounded, sorted directory tree.
 * Skips blocked/noisy folders, `.env*` secrets, and symlinks escaping the repo root.
 */
export function buildSafeRepoTree(
  repoRootReal,
  { maxDepth = 8, maxEntries = 2500 } = {}
) {
  let seen = 0;
  let totalFiles = 0;
  let truncated = false;

  function walk(dirAbs, depth) {
    if (depth > maxDepth || truncated) return [];
    let dirents;
    try {
      dirents = fs.readdirSync(dirAbs, { withFileTypes: true });
    } catch {
      return [];
    }

    const dirs = [];
    const files = [];

    for (const d of dirents) {
      if (seen >= maxEntries) {
        truncated = true;
        break;
      }
      const lower = d.name.toLowerCase();
      if (BLOCKED_SEGMENTS.has(lower) || lower === '.env' || lower.startsWith('.env.')) {
        continue;
      }
      if (d.name.startsWith('.') && d.name !== '.github' && !MARKDOWN_EXTS.has(path.extname(lower))) {
        // Hide dot-internals (.git, .cache, etc.) while keeping common docs/workflows readable
        if (d.isDirectory()) continue;
      }

      const fullAbs = path.join(dirAbs, d.name);
      let realAbs;
      let stat;
      try {
        realAbs = fs.realpathSync(fullAbs);
        if (!isPathInsideRoot(repoRootReal, realAbs)) continue;
        stat = fs.statSync(realAbs);
      } catch {
        continue;
      }

      const relPosix = toPosix(path.relative(repoRootReal, realAbs));
      if (isBlockedPathSegment(relPosix)) continue;

      seen += 1;
      if (stat.isDirectory()) {
        const children = walk(realAbs, depth + 1);
        dirs.push({
          path: relPosix,
          name: d.name,
          kind: 'dir',
          children,
        });
      } else if (stat.isFile()) {
        totalFiles += 1;
        const ext = path.extname(lower);
        const isMarkdown = MARKDOWN_EXTS.has(ext);
        files.push({
          path: relPosix,
          name: d.name,
          kind: 'file',
          sizeBytes: stat.size,
          ...(isMarkdown ? { isMarkdown: true } : {}),
        });
      }
    }

    dirs.sort((a, b) => a.name.localeCompare(b.name));
    files.sort((a, b) => a.name.localeCompare(b.name));
    return [...dirs, ...files];
  }

  const entries = walk(repoRootReal, 0);
  return { entries, truncated, totalFiles };
}

function shouldIgnoreWatchFile(filename) {
  if (!filename) return false;
  const posix = toPosix(String(filename));
  const lower = posix.toLowerCase();
  const segments = lower.split('/');
  for (const seg of segments) {
    if (
      seg === 'node_modules' ||
      seg === 'dist' ||
      seg === 'dist-portable' ||
      seg === 'build' ||
      seg === 'coverage' ||
      seg === '.git' ||
      seg === '.vite' ||
      seg === 'bin' ||
      seg === 'obj' ||
      seg === '.idea' ||
      seg === '.vscode' ||
      seg === '_archive' ||
      seg === '.archive' ||
      seg === 'testresults' ||
      seg === 'packages' ||
      seg === 'binaries' ||
      seg === 'intermediate' ||
      seg === 'saved' ||
      seg === 'deriveddatacache' ||
      seg === '.ruff_cache' ||
      seg === '__pycache__' ||
      seg === '.venv' ||
      seg === 'venv'
    ) {
      return true;
    }
  }
  if (
    lower.endsWith('.tmp') ||
    lower.endsWith('.swp') ||
    lower.endsWith('.swx') ||
    lower.endsWith('~') ||
    lower.includes('.tmp.')
  ) {
    return true;
  }
  const ext = path.extname(lower);
  if (ext && !WATCH_SOURCE_EXTS.has(ext)) {
    return true;
  }
  return false;
}

function sendJson(ws, payload) {
  if (ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

function startCompanion() {
  const { port, root, token, uiDir, hostTools, excludeTests } = parseArgs(process.argv.slice(2));
  const uiDistReal = resolveUiDistDir(uiDir);
  const resolvedRoot = path.resolve(root);
  if (!fs.existsSync(resolvedRoot) || !fs.statSync(resolvedRoot).isDirectory()) {
    console.error(`Target directory does not exist: ${resolvedRoot}`);
    process.exit(1);
  }

  const repoRootReal = fs.realpathSync(resolvedRoot);
  const npmCliJs = path.join(
    path.dirname(process.execPath),
    'node_modules',
    'npm',
    'bin',
    'npm-cli.js'
  );
  const companionDir = path.dirname(fileURLToPath(import.meta.url));
  const localScanScript = path.join(companionDir, 'scan-repo.mjs');

  let latestBlueprint = null;
  let isReady = false;
  let initialScanMs = 0;
  let lastScanError = null;
  let projectName = path.basename(repoRootReal).toUpperCase();
  let watchDebounceTimer = null;
  let pendingChangedFile = null;
  let activeRun = null;
  let runSeq = 1;

  const wss = new WebSocketServer({
    noServer: true,
    maxPayload: 128 * 1024 * 1024,
  });

  function broadcast(payload) {
    const encoded = JSON.stringify(payload);
    for (const client of wss.clients) {
      if (client.readyState === WebSocket.OPEN) {
        client.send(encoded);
      }
    }
  }

  function broadcastOverlay(reason) {
    try {
      const overlay = loadOverlayWithStaleness(repoRootReal, latestBlueprint);
      broadcast({
        type: 'overlay:update',
        overlay,
        reason,
        timestamp: new Date().toISOString(),
      });
      return overlay;
    } catch (err) {
      console.warn(`[companion] overlay load warning: ${err instanceof Error ? err.message : String(err)}`);
      return null;
    }
  }

  function broadcastGhostDiffs(reason) {
    try {
      const ghostStore = loadGhostDiffs(repoRootReal);
      broadcast({
        type: 'ghost:update',
        ghostStore,
        reason,
        timestamp: new Date().toISOString(),
      });
      return ghostStore;
    } catch (err) {
      console.warn(`[companion] ghost diff load warning: ${err instanceof Error ? err.message : String(err)}`);
      return null;
    }
  }

  function runScanAndBroadcast(reason, changedFile) {
    try {
      const blueprint = scanRepository(repoRootReal, { hostTools, excludeTests });
      latestBlueprint = blueprint;
      projectName = blueprint.project || projectName;
      broadcast({
        type: 'blueprint:update',
        blueprint,
        reason,
        changedFile: changedFile || undefined,
        timestamp: new Date().toISOString(),
      });
      broadcastOverlay('scan');
      broadcastGhostDiffs('scan');
      return blueprint;
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      console.error(`[companion] scan failed (${reason}): ${message}`);
      broadcast({
        type: 'error',
        message: `Scan failed: ${message}`,
      });
      return null;
    }
  }

  function scheduleWatchRescan(relFilename) {
    pendingChangedFile = relFilename || pendingChangedFile;
    if (watchDebounceTimer) {
      clearTimeout(watchDebounceTimer);
    }
    const debounce =
      latestBlueprint && latestBlueprint.mesoNodes.length > 2500 ? 1200 : DEBOUNCE_MS;
    watchDebounceTimer = setTimeout(() => {
      const changed = pendingChangedFile;
      pendingChangedFile = null;
      watchDebounceTimer = null;
      runScanAndBroadcast('watch', changed);
    }, debounce);
  }

  function finishActiveRun(runId, commandId, code, startedAt, extraSummary) {
    if (activeRun && activeRun.runId === runId) {
      if (activeRun.timeoutTimer) {
        clearTimeout(activeRun.timeoutTimer);
      }
      activeRun = null;
    }
    if (extraSummary) {
      broadcast({
        type: 'cmd:output',
        runId,
        commandId,
        stream: 'stdout',
        line: extraSummary,
      });
    }
    broadcast({
      type: 'cmd:exit',
      runId,
      commandId,
      code: typeof code === 'number' ? code : 1,
      durationMs: Date.now() - startedAt,
    });
  }

  function handleRunCommand(ws, rawCommandId) {
    if (typeof rawCommandId !== 'string' || !ALLOWLISTED_COMMANDS.has(rawCommandId)) {
      sendJson(ws, {
        type: 'error',
        message: `Disallowed command "${String(rawCommandId)}". Allowlist: tsc, build, scan, test.`,
      });
      return;
    }

    if (activeRun) {
      sendJson(ws, {
        type: 'error',
        message: `Command "${activeRun.commandId}" is already running. Cancel it or wait for exit.`,
      });
      return;
    }

    const commandId = rawCommandId;
    const capabilities = buildCommandCapabilities(repoRootReal, npmCliJs);
    const runId = `run-${runSeq++}`;
    const startedAt = Date.now();

    if (commandId === 'test' && !capabilities.test.configured) {
      broadcast({
        type: 'cmd:started',
        runId,
        commandId,
        label: 'test (not configured)',
      });
      broadcast({
        type: 'cmd:output',
        runId,
        commandId,
        stream: 'stdout',
        line: `No "test" script configured in ${projectName} package.json. Available: tsc, build, scan.`,
      });
      broadcast({
        type: 'cmd:exit',
        runId,
        commandId,
        code: 0,
        durationMs: Date.now() - startedAt,
      });
      return;
    }

    if (commandId === 'scan' && !fs.existsSync(path.join(repoRootReal, 'scripts', 'scan-repo.mjs'))) {
      broadcast({
        type: 'cmd:started',
        runId,
        commandId,
        label: 'scan-repo.mjs (in-process)',
      });
      const bp = runScanAndBroadcast('scan');
      broadcast({
        type: 'cmd:output',
        runId,
        commandId,
        stream: bp ? 'stdout' : 'stderr',
        line: bp
          ? `Scanned ${bp.project}: ${bp.clusters.length} clusters, ${bp.mesoNodes.length} modules.`
          : 'Scan failed.',
      });
      broadcast({
        type: 'cmd:exit',
        runId,
        commandId,
        code: bp ? 0 : 1,
        durationMs: Date.now() - startedAt,
      });
      return;
    }

    let args;
    let label;
    if (commandId === 'tsc') {
      const tscBin = path.join(repoRootReal, 'node_modules', 'typescript', 'bin', 'tsc');
      if (!fs.existsSync(tscBin)) {
        sendJson(ws, {
          type: 'error',
          message: 'TypeScript compiler (node_modules/typescript/bin/tsc) not found in target repo.',
        });
        return;
      }
      args = [tscBin, '--noEmit', '--pretty', 'false'];
      label = 'tsc --noEmit';
    } else if (commandId === 'build') {
      if (!capabilities.build.configured) {
        sendJson(ws, {
          type: 'error',
          message: 'No "build" script configured in target repo package.json.',
        });
        return;
      }
      args = [npmCliJs, 'run', 'build'];
      label = 'npm run build';
    } else if (commandId === 'scan') {
      const targetScanScript = fs.existsSync(path.join(repoRootReal, 'scripts', 'scan-repo.mjs'))
        ? path.join(repoRootReal, 'scripts', 'scan-repo.mjs')
        : localScanScript;
      args = [targetScanScript, repoRootReal];
      label = 'scan-repo.mjs';
    } else {
      args = [npmCliJs, 'run', 'test'];
      label = 'npm run test';
    }

    broadcast({
      type: 'cmd:started',
      runId,
      commandId,
      label,
    });

    const child = spawn(process.execPath, args, {
      cwd: repoRootReal,
      shell: false,
      windowsHide: true,
    });

    let emittedAnyLine = false;
    let finalized = false;
    const buffers = { stdout: '', stderr: '' };

    const flushBuffer = (stream, chunk, isFinal = false) => {
      const text = buffers[stream] + stripAnsi(chunk);
      const parts = text.split(/\r?\n/);
      buffers[stream] = isFinal ? '' : parts.pop() ?? '';
      for (const rawLine of parts) {
        const line = rawLine.trimEnd();
        if (!line) continue;
        emittedAnyLine = true;
        broadcast({
          type: 'cmd:output',
          runId,
          commandId,
          stream,
          line,
        });
      }
      if (isFinal && buffers[stream]) {
        const tail = buffers[stream].trimEnd();
        buffers[stream] = '';
        if (tail) {
          emittedAnyLine = true;
          broadcast({
            type: 'cmd:output',
            runId,
            commandId,
            stream,
            line: tail,
          });
        }
      }
    };

    const timeoutTimer = setTimeout(() => {
      if (finalized) return;
      broadcast({
        type: 'cmd:output',
        runId,
        commandId,
        stream: 'stderr',
        line: `Command "${commandId}" timed out after ${CMD_TIMEOUT_MS / 1000}s and was terminated.`,
      });
      child.kill('SIGKILL');
    }, CMD_TIMEOUT_MS);

    activeRun = { runId, commandId, child, timeoutTimer, startedAt };

    child.stdout.on('data', (buf) => flushBuffer('stdout', buf.toString('utf8')));
    child.stderr.on('data', (buf) => flushBuffer('stderr', buf.toString('utf8')));

    child.on('error', (err) => {
      if (finalized) return;
      finalized = true;
      broadcast({
        type: 'cmd:output',
        runId,
        commandId,
        stream: 'stderr',
        line: `Failed to start "${commandId}": ${err.message}`,
      });
      finishActiveRun(runId, commandId, 1, startedAt);
    });

    child.on('close', (code) => {
      if (finalized) return;
      finalized = true;
      flushBuffer('stdout', '', true);
      flushBuffer('stderr', '', true);

      let summary = null;
      if (commandId === 'tsc' && code === 0 && !emittedAnyLine) {
        summary = 'tsc --noEmit passed (0 errors).';
      }
      if (commandId === 'scan' && code === 0) {
        runScanAndBroadcast('scan');
      }
      finishActiveRun(runId, commandId, code, startedAt, summary);
    });
  }

  function handleMessage(ws, rawData) {
    let msg;
    try {
      msg = JSON.parse(String(rawData));
    } catch {
      sendJson(ws, { type: 'error', message: 'Malformed JSON message.' });
      return;
    }

    if (!msg || typeof msg !== 'object' || typeof msg.type !== 'string') {
      sendJson(ws, { type: 'error', message: 'Invalid message envelope.' });
      return;
    }

    switch (msg.type) {
      case 'rescan': {
        runScanAndBroadcast('scan');
        break;
      }

      case 'repo:tree': {
        const requestId = typeof msg.requestId === 'string' ? msg.requestId : '';
        try {
          const result = buildSafeRepoTree(repoRootReal);
          sendJson(ws, {
            type: 'repo:tree:result',
            requestId,
            ...result,
          });
        } catch (err) {
          sendJson(ws, {
            type: 'repo:tree:error',
            requestId,
            error: err instanceof Error ? err.message : String(err),
          });
        }
        break;
      }

      case 'file:read': {
        const requestId = typeof msg.requestId === 'string' ? msg.requestId : '';
        const filePath = typeof msg.filePath === 'string' ? msg.filePath : '';
        try {
          const result = readSafeRepoFile(repoRootReal, filePath);
          sendJson(ws, {
            type: 'file:content',
            requestId,
            filePath: result.filePath,
            content: result.content,
            mtimeMs: result.mtimeMs,
          });
        } catch (err) {
          sendJson(ws, {
            type: 'file:error',
            requestId,
            filePath,
            error: err instanceof Error ? err.message : String(err),
          });
        }
        break;
      }

      case 'file:micro': {
        const requestId = typeof msg.requestId === 'string' ? msg.requestId : '';
        const filePath = typeof msg.filePath === 'string' ? msg.filePath : '';
        try {
          const result = readSafeRepoFile(repoRootReal, filePath);
          const safe = { abs: result.abs, relPosix: result.filePath };
          const content = result.content;
          const matchedNode = latestBlueprint?.mesoNodes?.find(
            (n) => String(n.filePath || '').replace(/\\/g, '/').toLowerCase() === safe.relPosix.toLowerCase()
          );
          const nodeById = new Map(
            (latestBlueprint?.mesoNodes ?? []).map((n) => [n.id, n])
          );
          const allEdges =
            latestBlueprint?.fileEdges?.length > 0
              ? latestBlueprint.fileEdges
              : latestBlueprint?.mesoEdges ?? [];
          const callers = matchedNode
            ? Array.from(
                new Set(
                  allEdges
                    .filter((e) => e.target === matchedNode.id)
                    .map((e) => nodeById.get(e.source)?.name)
                    .filter(Boolean)
                )
              )
            : [];
          const imports = matchedNode
            ? Array.from(
                new Set(
                  allEdges
                    .filter((e) => e.source === matchedNode.id)
                    .map((e) => nodeById.get(e.target)?.name)
                    .filter(Boolean)
                )
              )
            : [];
          const exportsList = Array.isArray(matchedNode?.contractJson?.exports)
            ? matchedNode.contractJson.exports.map(String)
            : [];
          const anatomy = buildMicroAnatomy(safe.abs, content, {
            language: matchedNode?.contractJson?.language,
            filePath: safe.relPosix,
            diagnostics: matchedNode?.lintDiagnostics ?? [],
            callers,
            imports,
            exports: exportsList,
          });
          sendJson(ws, {
            type: 'file:micro:result',
            requestId,
            filePath: safe.relPosix,
            anatomy,
          });
        } catch (err) {
          sendJson(ws, {
            type: 'file:micro:error',
            requestId,
            filePath,
            error: err instanceof Error ? err.message : String(err),
          });
        }
        break;
      }

      case 'file:write': {
        const requestId = typeof msg.requestId === 'string' ? msg.requestId : '';
        const filePath = typeof msg.filePath === 'string' ? msg.filePath : '';
        try {
          const saved = writeSafeRepoFile(repoRootReal, filePath, msg.content);
          sendJson(ws, {
            type: 'file:saved',
            requestId,
            filePath: saved.filePath,
            bytes: saved.bytes,
            mtimeMs: saved.mtimeMs,
          });
          runScanAndBroadcast('write', saved.filePath);
        } catch (err) {
          sendJson(ws, {
            type: 'file:error',
            requestId,
            filePath,
            error: err instanceof Error ? err.message : String(err),
          });
        }
        break;
      }

      case 'cmd:run': {
        handleRunCommand(ws, msg.commandId);
        break;
      }

      case 'overlay:clear': {
        try {
          clearOverlayAnnotations(
            repoRootReal,
            {
              noteId: typeof msg.noteId === 'string' ? msg.noteId : undefined,
              staleOnly: Boolean(msg.staleOnly),
              clearAll: Boolean(msg.clearAll),
            },
            latestBlueprint
          );
          broadcastOverlay('clear');
        } catch (err) {
          sendJson(ws, {
            type: 'error',
            message: `Failed to clear AI overlay: ${err instanceof Error ? err.message : String(err)}`,
          });
        }
        break;
      }

      case 'ghost:decide': {
        try {
          const proposalId = typeof msg.proposalId === 'string' ? msg.proposalId : '';
          const decision = msg.decision === 'approved' || msg.decision === 'rejected' ? msg.decision : '';
          const note = typeof msg.note === 'string' ? msg.note : undefined;
          if (!proposalId || !decision) {
            sendJson(ws, { type: 'error', message: 'ghost:decide requires proposalId and decision (approved|rejected).' });
            break;
          }
          setGhostDecision(repoRootReal, proposalId, decision, note);
          broadcastGhostDiffs('decide');
        } catch (err) {
          sendJson(ws, {
            type: 'error',
            message: `Failed to record Ghost Diff decision: ${err instanceof Error ? err.message : String(err)}`,
          });
        }
        break;
      }

      case 'ghost:clear': {
        try {
          clearGhostProposals(repoRootReal, {
            proposalId: typeof msg.proposalId === 'string' ? msg.proposalId : undefined,
            clearAll: Boolean(msg.clearAll),
          });
          broadcastGhostDiffs('clear');
        } catch (err) {
          sendJson(ws, {
            type: 'error',
            message: `Failed to clear Ghost Diff proposals: ${err instanceof Error ? err.message : String(err)}`,
          });
        }
        break;
      }

      case 'cmd:cancel': {
        if (activeRun && activeRun.child) {
          activeRun.child.kill('SIGTERM');
          sendJson(ws, {
            type: 'cmd:output',
            runId: activeRun.runId,
            commandId: activeRun.commandId,
            stream: 'stderr',
            line: `Cancelling "${activeRun.commandId}"…`,
          });
        }
        break;
      }

      default: {
        sendJson(ws, {
          type: 'error',
          message: `Unsupported message type "${msg.type}".`,
        });
      }
    }
  }

  // Initial scan on boot
  console.log(`[companion] Scanning ${repoRootReal}${excludeTests ? ' (--no-tests)' : ''}...`);
  const scanStart = Date.now();
  try {
    latestBlueprint = scanRepository(repoRootReal, { hostTools, excludeTests });
    projectName = latestBlueprint.project || projectName;
    const elapsedSec = ((Date.now() - scanStart) / 1000).toFixed(2);
    const payloadMb = (Buffer.byteLength(JSON.stringify(latestBlueprint), 'utf8') / 1048576).toFixed(2);
    console.log(
      `[companion] Scan complete in ${elapsedSec}s: ${latestBlueprint.clusters.length} cluster(s), ${latestBlueprint.mesoNodes.length} module(s), ${latestBlueprint.macroEdges.length} macro edge(s), ${payloadMb} MB JSON${latestBlueprint.compactMode ? ' [compact]' : ''}`
    );
    if (latestBlueprint.compactMode) {
      console.log(
        '[companion] Mega-repo compact mode active (pass --no-tests to exclude test files for faster rescans).'
      );
    }
    if (latestBlueprint.unscannedSummary?.totalSkippedFiles) {
      const topExts = latestBlueprint.unscannedSummary.byExtension
        .slice(0, 4)
        .map((e) => `${e.ext}:${e.count}`)
        .join(', ');
      console.log(
        `[companion] Unscanned code files (${latestBlueprint.unscannedSummary.totalSkippedFiles}): ${topExts}`
      );
    }
  } catch (err) {
    console.warn(
      `[companion] initial scan warning: ${err instanceof Error ? err.message : String(err)}`
    );
  }

  const server = http.createServer((req, res) => {
    const reqOrigin = req.headers.origin;
    if (reqOrigin && !ALLOWED_ORIGIN_RE.test(reqOrigin)) {
      res.writeHead(403, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: false, error: 'Origin rejected' }));
      return;
    }

    if (reqOrigin && ALLOWED_ORIGIN_RE.test(reqOrigin)) {
      res.setHeader('Access-Control-Allow-Origin', reqOrigin);
      res.setHeader('Vary', 'Origin');
      res.setHeader('Access-Control-Allow-Headers', 'Content-Type, x-codespace-token');
    }

    if (req.method === 'OPTIONS') {
      res.writeHead(204);
      res.end();
      return;
    }

    const reqUrl = new URL(req.url || '/', `http://${HOST}:${port}`);
    if (req.method === 'GET' && reqUrl.pathname === '/health') {
      if (token) {
        const provided =
          reqUrl.searchParams.get('token') ||
          (typeof req.headers['x-codespace-token'] === 'string'
            ? req.headers['x-codespace-token']
            : '');
        if (!tokensEqual(token, provided)) {
          res.writeHead(401, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ ok: false, error: 'Invalid companion token' }));
          return;
        }
      }
      const commands = buildCommandCapabilities(repoRootReal, npmCliJs);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(
        JSON.stringify({
          ok: true,
          ready: isReady,
          clusters: latestBlueprint?.clusters?.length ?? 0,
          modules: latestBlueprint?.mesoNodes?.length ?? 0,
          scanMs: initialScanMs,
          scanError: lastScanError,
          version: SCHEMA_VERSION,
          project: projectName,
          targetDir: repoRootReal,
          uiMounted: Boolean(uiDistReal),
          commands,
        })
      );
      return;
    }

    if (tryServeStaticUi(req, res, reqUrl.pathname, uiDistReal)) {
      return;
    }

    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ok: false, error: 'Not found' }));
  });

  server.on('upgrade', (req, socket, head) => {
    const reqOrigin = req.headers.origin;
    if (!reqOrigin || !ALLOWED_ORIGIN_RE.test(reqOrigin)) {
      socket.write('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');
      socket.destroy();
      return;
    }

    const reqUrl = new URL(req.url || '/', `http://${HOST}:${port}`);
    if (token) {
      const provided = reqUrl.searchParams.get('token') || '';
      if (!tokensEqual(token, provided)) {
        socket.write('HTTP/1.1 401 Unauthorized\r\nConnection: close\r\n\r\n');
        socket.destroy();
        return;
      }
    }

    wss.handleUpgrade(req, socket, head, (ws) => {
      wss.emit('connection', ws, req);
    });
  });

  wss.on('connection', (ws) => {
    const commands = buildCommandCapabilities(repoRootReal, npmCliJs);
    sendJson(ws, {
      type: 'hello',
      version: SCHEMA_VERSION,
      project: projectName,
      targetDir: repoRootReal,
      commands,
    });

    if (latestBlueprint) {
      sendJson(ws, {
        type: 'blueprint:update',
        blueprint: latestBlueprint,
        reason: 'initial',
        timestamp: new Date().toISOString(),
      });
      sendJson(ws, {
        type: 'overlay:update',
        overlay: loadOverlayWithStaleness(repoRootReal, latestBlueprint),
        reason: 'initial',
        timestamp: new Date().toISOString(),
      });
      sendJson(ws, {
        type: 'ghost:update',
        ghostStore: loadGhostDiffs(repoRootReal),
        reason: 'initial',
        timestamp: new Date().toISOString(),
      });
    } else {
      runScanAndBroadcast('initial');
    }

    ws.on('message', (data) => handleMessage(ws, data));
  });

  const candidateSrcDir = path.join(repoRootReal, 'src');
  const hasSourceFilesIn = (dir) => {
    try {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        if (entry.isDirectory()) {
          if (BLOCKED_SEGMENTS.has(entry.name.toLowerCase())) continue;
          if (hasSourceFilesIn(path.join(dir, entry.name))) return true;
        } else if (WATCH_SOURCE_EXTS.has(path.extname(entry.name).toLowerCase())) {
          return true;
        }
      }
    } catch {
      return false;
    }
    return false;
  };
  const hasSiblingSourceDirs = () => {
    try {
      for (const entry of fs.readdirSync(repoRootReal, { withFileTypes: true })) {
        if (!entry.isDirectory()) continue;
        const lower = entry.name.toLowerCase();
        if (lower === 'src' || BLOCKED_SEGMENTS.has(lower)) continue;
        if (hasSourceFilesIn(path.join(repoRootReal, entry.name))) return true;
      }
    } catch {
      return false;
    }
    return false;
  };
  const watchDir =
    fs.existsSync(candidateSrcDir) &&
    fs.statSync(candidateSrcDir).isDirectory() &&
    hasSourceFilesIn(candidateSrcDir) &&
    !hasSiblingSourceDirs()
      ? candidateSrcDir
      : repoRootReal;

  let watcher = null;
  try {
    watcher = fs.watch(watchDir, { recursive: true }, (_eventType, filename) => {
      if (shouldIgnoreWatchFile(filename)) return;
      const relDisplay = filename
        ? toPosix(path.relative(repoRootReal, path.join(watchDir, String(filename))))
        : null;
      scheduleWatchRescan(relDisplay);
    });
    watcher.on('error', (err) => {
      console.warn(`[companion] watcher error: ${err.message}`);
    });
  } catch (err) {
    console.warn(
      `[companion] could not start recursive watcher on ${watchDir}: ${err instanceof Error ? err.message : String(err)}`
    );
  }

  // Watch isolated AI Semantic Overlay cache file for live MCP updates
  const overlayDir = getOverlayDir();
  const overlayTargetBase = path.basename(getOverlayFilePath(repoRootReal)).toLowerCase();
  let overlayDebounceTimer = null;
  let overlayWatcher = null;
  try {
    fs.mkdirSync(overlayDir, { recursive: true });
    overlayWatcher = fs.watch(overlayDir, (_eventType, filename) => {
      if (filename && String(filename).toLowerCase() !== overlayTargetBase) return;
      if (overlayDebounceTimer) clearTimeout(overlayDebounceTimer);
      overlayDebounceTimer = setTimeout(() => {
        overlayDebounceTimer = null;
        broadcastOverlay('watch');
      }, 150);
    });
    overlayWatcher.on('error', (err) => {
      console.warn(`[companion] overlay watcher error: ${err.message}`);
    });
  } catch (err) {
    console.warn(
      `[companion] could not watch overlay dir ${overlayDir}: ${err instanceof Error ? err.message : String(err)}`
    );
  }

  // Watch isolated Live MCP Ghost Diff store for live pre-flight updates
  const ghostDir = getGhostDir();
  const ghostTargetBase = path.basename(getGhostFilePath(repoRootReal)).toLowerCase();
  let ghostDebounceTimer = null;
  let ghostWatcher = null;
  try {
    fs.mkdirSync(ghostDir, { recursive: true });
    ghostWatcher = fs.watch(ghostDir, (_eventType, filename) => {
      if (filename && String(filename).toLowerCase() !== ghostTargetBase) return;
      if (ghostDebounceTimer) clearTimeout(ghostDebounceTimer);
      ghostDebounceTimer = setTimeout(() => {
        ghostDebounceTimer = null;
        broadcastGhostDiffs('watch');
      }, 150);
    });
    ghostWatcher.on('error', (err) => {
      console.warn(`[companion] ghost diff watcher error: ${err.message}`);
    });
  } catch (err) {
    console.warn(
      `[companion] could not watch ghost diff dir ${ghostDir}: ${err instanceof Error ? err.message : String(err)}`
    );
  }

  server.listen(port, HOST, () => {
    console.log(`[CodeSpace] Scanning ${repoRootReal}...`);
    const scanStart = Date.now();
    const initialBp = runScanAndBroadcast('initial');
    initialScanMs = Date.now() - scanStart;
    if (initialBp) {
      isReady = true;
      lastScanError = null;
      console.log(
        `[CodeSpace] Ready (${initialBp.clusters.length} clusters, ${initialBp.mesoNodes.length} modules, ${initialScanMs}ms)`
      );
    } else {
      isReady = false;
      lastScanError = 'Initial repository scan failed.';
    }
    console.log(
      `CodeSpace 2050 Companion listening on http://${HOST}:${port} (ws://${HOST}:${port})`
    );
    if (uiDistReal) {
      console.log(`UI + Live Link ready at: http://${HOST}:${port}/ (serving ${uiDistReal})`);
    } else {
      console.log('Static UI not mounted (run "npm run build" to serve the UI directly from this port).');
    }
    console.log(`Target repo: ${repoRootReal}`);
    console.log(`Watching: ${watchDir}`);
    if (token) {
      console.log('Auth token check: ENABLED');
    }
  });

  const shutdown = () => {
    if (watchDebounceTimer) clearTimeout(watchDebounceTimer);
    if (overlayDebounceTimer) clearTimeout(overlayDebounceTimer);
    if (overlayWatcher) {
      overlayWatcher.close();
      overlayWatcher = null;
    }
    if (ghostDebounceTimer) clearTimeout(ghostDebounceTimer);
    if (ghostWatcher) {
      ghostWatcher.close();
      ghostWatcher = null;
    }
    if (watcher) {
      watcher.close();
      watcher = null;
    }
    if (activeRun && activeRun.child) {
      activeRun.child.kill('SIGTERM');
    }
    for (const client of wss.clients) {
      client.close(1001, 'Server shutting down');
    }
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 1500).unref();
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

const isDirectMain = (() => {
  try {
    return (
      Boolean(process.argv[1]) &&
      path.resolve(process.argv[1]) === path.resolve(fileURLToPath(import.meta.url))
    );
  } catch {
    return false;
  }
})();

if (isDirectMain) {
  startCompanion();
}
