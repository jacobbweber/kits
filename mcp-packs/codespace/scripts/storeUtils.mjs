/**
 * Shared pure Node.js ESM helpers for isolated user-cache stores
 * (`overlayStore.mjs` & `ghostDiffStore.mjs`). Zero external dependencies.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

export function toPosix(p) {
  return String(p || '').replace(/\\/g, '/');
}

export function clampText(val, maxLen) {
  return String(val ?? '').trim().replace(/\r\n/g, '\n').slice(0, maxLen);
}

export function safeRealPath(dirPath) {
  const resolved = path.resolve(dirPath);
  try {
    return fs.realpathSync(resolved);
  } catch {
    return resolved;
  }
}

export function getRepoHash(repoRoot) {
  const canonical = safeRealPath(repoRoot).toLowerCase();
  return crypto.createHash('sha256').update(canonical).digest('hex').slice(0, 16);
}

export function writeJsonAtomic(filePath, dataObj) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmpPath = `${filePath}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
  fs.writeFileSync(tmpPath, JSON.stringify(dataObj, null, 2), 'utf8');
  fs.renameSync(tmpPath, filePath);
  return filePath;
}
