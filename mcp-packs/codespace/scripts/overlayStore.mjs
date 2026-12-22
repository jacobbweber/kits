/**
 * CodeSpace 2050 — Isolated AI Semantic Overlay Store (H1.3 / ADR-0001)
 *
 * Pure Node.js ESM with zero external dependencies.
 * Stores optional AI commentary strictly OUTSIDE CodeSpaceBlueprint v2050.4 so
 * deterministic structure and probabilistic commentary can never blur.
 *
 * Default storage: ~/.codespace/overlays/<repo-hash>.json (zero repo pollution).
 * Override via CODESPACE_OVERLAY_DIR env var (used by tests & isolated QA).
 * Read-only fallback: <repoRoot>/.codespace/overlay.json if no user-cache file exists.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  clampText,
  getRepoHash,
  safeRealPath,
  toPosix,
  writeJsonAtomic,
} from './storeUtils.mjs';

export { getRepoHash };

export const OVERLAY_SCHEMA_VERSION = '2050.4-overlay.1';
const MAX_ANNOTATIONS = 200;
const VALID_TARGET_KINDS = new Set(['cluster', 'module', 'edge']);
const VALID_CATEGORIES = new Set(['intent', 'pattern', 'judgment', 'teaching']);
const VALID_RISK_LEVELS = new Set(['info', 'watch', 'high']);

export function getOverlayDir() {
  if (process.env.CODESPACE_OVERLAY_DIR) {
    return path.resolve(process.env.CODESPACE_OVERLAY_DIR);
  }
  return path.join(os.homedir(), '.codespace', 'overlays');
}

export function getOverlayFilePath(repoRoot) {
  return path.join(getOverlayDir(), `${getRepoHash(repoRoot)}.json`);
}

export function getRepoSidecarOverlayPath(repoRoot) {
  return path.join(safeRealPath(repoRoot), '.codespace', 'overlay.json');
}

export function computeFileContentHash(absFilePath) {
  try {
    const buf = fs.readFileSync(absFilePath);
    return crypto.createHash('sha256').update(buf).digest('hex').slice(0, 16);
  } catch {
    return null;
  }
}

function emptyOverlay(repoRoot, storagePath) {
  const canonical = safeRealPath(repoRoot);
  return {
    schemaVersion: OVERLAY_SCHEMA_VERSION,
    repoRoot: canonical,
    repoHash: getRepoHash(canonical),
    storagePath: storagePath || getOverlayFilePath(canonical),
    updatedAt: new Date().toISOString(),
    annotations: [],
  };
}

function normalizeOverlay(parsed, repoRoot, storagePath) {
  const canonical = safeRealPath(repoRoot);
  const rawList = Array.isArray(parsed?.annotations) ? parsed.annotations : [];
  const annotations = [];
  for (const item of rawList) {
    if (!item || typeof item !== 'object') continue;
    if (!VALID_TARGET_KINDS.has(item.targetKind)) continue;
    if (!VALID_CATEGORIES.has(item.category)) continue;
    const targetId = clampText(item.targetId, 240);
    const title = clampText(item.title, 120);
    const summary = clampText(item.summary, 900);
    if (!targetId || !title || !summary) continue;

    const invariants = Array.isArray(item.invariants)
      ? item.invariants
          .map((x) => clampText(x, 180))
          .filter(Boolean)
          .slice(0, 6)
      : undefined;
    const patternName = item.patternName ? clampText(item.patternName, 80) : undefined;
    const riskLevel = VALID_RISK_LEVELS.has(item.riskLevel) ? item.riskLevel : undefined;
    const filePath = item.filePath ? toPosix(clampText(item.filePath, 320)) : undefined;
    const contentHash = item.contentHash ? clampText(item.contentHash, 32) : undefined;
    const id = clampText(item.id || `${item.targetKind}:${targetId}:${item.category}`, 280);

    annotations.push({
      id,
      targetKind: item.targetKind,
      targetId,
      ...(filePath ? { filePath } : {}),
      category: item.category,
      title,
      summary,
      ...(invariants && invariants.length > 0 ? { invariants } : {}),
      ...(patternName ? { patternName } : {}),
      ...(riskLevel ? { riskLevel } : {}),
      author: clampText(item.author || 'mcp-agent', 60),
      updatedAt: typeof item.updatedAt === 'string' ? item.updatedAt : new Date().toISOString(),
      ...(contentHash ? { contentHash } : {}),
    });
  }

  return {
    schemaVersion: OVERLAY_SCHEMA_VERSION,
    repoRoot: canonical,
    repoHash: getRepoHash(canonical),
    storagePath: storagePath || getOverlayFilePath(canonical),
    updatedAt: typeof parsed?.updatedAt === 'string' ? parsed.updatedAt : new Date().toISOString(),
    annotations: annotations.slice(0, MAX_ANNOTATIONS),
  };
}

/**
 * Read raw overlay JSON from user cache first, falling back read-only to <repo>/.codespace/overlay.json.
 */
export function readRawOverlay(repoRoot) {
  const userPath = getOverlayFilePath(repoRoot);
  if (fs.existsSync(userPath)) {
    try {
      const parsed = JSON.parse(fs.readFileSync(userPath, 'utf8'));
      return normalizeOverlay(parsed, repoRoot, userPath);
    } catch {
      return emptyOverlay(repoRoot, userPath);
    }
  }

  const sidecarPath = getRepoSidecarOverlayPath(repoRoot);
  if (fs.existsSync(sidecarPath)) {
    try {
      const parsed = JSON.parse(fs.readFileSync(sidecarPath, 'utf8'));
      return normalizeOverlay(parsed, repoRoot, sidecarPath);
    } catch {
      return emptyOverlay(repoRoot, userPath);
    }
  }

  return emptyOverlay(repoRoot, userPath);
}

/**
 * Write overlay atomically (temp file + rename) to the local user cache path.
 */
function writeOverlayAtomic(repoRoot, overlay) {
  const targetPath = getOverlayFilePath(repoRoot);
  const payload = {
    schemaVersion: OVERLAY_SCHEMA_VERSION,
    repoRoot: safeRealPath(repoRoot),
    repoHash: getRepoHash(repoRoot),
    updatedAt: new Date().toISOString(),
    annotations: (overlay.annotations || []).slice(0, MAX_ANNOTATIONS).map((a) => {
      const { stale: _s, staleReason: _r, ...clean } = a;
      return clean;
    }),
  };
  writeJsonAtomic(targetPath, payload);
  return { ...payload, storagePath: targetPath };
}

/**
 * Check every annotation against the deterministic blueprint and live disk file hashes.
 */
export function evaluateOverlayStaleness(overlay, repoRoot, blueprint) {
  const canonical = safeRealPath(repoRoot);
  if (!blueprint) {
    return { ...overlay, annotations: overlay.annotations.map((a) => ({ ...a, stale: false })) };
  }

  const clusterIds = new Set((blueprint.clusters ?? []).map((c) => c.id));
  const mesoById = new Map((blueprint.mesoNodes ?? []).map((n) => [n.id, n]));
  const edgeKeys = new Set();
  for (const e of blueprint.macroEdges ?? []) {
    if (e?.source && e?.target) edgeKeys.add(`${e.source}->${e.target}`);
  }
  for (const e of blueprint.mesoEdges ?? []) {
    if (e?.source && e?.target) edgeKeys.add(`${e.source}->${e.target}`);
  }
  for (const e of blueprint.fileEdges ?? []) {
    if (e?.source && e?.target) edgeKeys.add(`${e.source}->${e.target}`);
  }

  const evaluated = overlay.annotations.map((a) => {
    let stale = false;
    let staleReason;

    if (a.targetKind === 'cluster') {
      if (!clusterIds.has(a.targetId)) {
        stale = true;
        staleReason = `Cluster "${a.targetId}" no longer exists in the latest scan.`;
      }
    } else if (a.targetKind === 'module') {
      const node = mesoById.get(a.targetId);
      if (!node) {
        stale = true;
        staleReason = `Module "${a.filePath || a.targetId}" no longer exists in the latest scan.`;
      } else if (a.contentHash) {
        const relPath = node.filePath || a.filePath;
        const absFile = relPath ? path.join(canonical, relPath) : null;
        const currentHash = absFile ? computeFileContentHash(absFile) : null;
        if (!currentHash) {
          stale = true;
          staleReason = `Source file "${relPath}" could not be read for hash check.`;
        } else if (currentHash !== a.contentHash) {
          stale = true;
          staleReason = 'Source file changed on disk since this AI note was written.';
        }
      }
    } else if (a.targetKind === 'edge') {
      if (!edgeKeys.has(a.targetId)) {
        stale = true;
        staleReason = `Edge "${a.targetId}" no longer exists in the latest scan.`;
      }
    }

    return {
      ...a,
      stale,
      ...(staleReason ? { staleReason } : {}),
    };
  });

  return {
    ...overlay,
    annotations: evaluated,
  };
}

export function loadOverlayWithStaleness(repoRoot, blueprint) {
  const raw = readRawOverlay(repoRoot);
  return evaluateOverlayStaleness(raw, repoRoot, blueprint);
}

/**
 * Validate and upsert one AI semantic annotation keyed to a deterministic entity ID.
 */
export function upsertOverlayAnnotation(repoRoot, input, blueprint) {
  const canonical = safeRealPath(repoRoot);
  const targetKind = String(input?.targetKind || '').trim();
  const targetId = clampText(input?.targetId, 240);
  const category = String(input?.category || '').trim();
  const title = clampText(input?.title, 120);
  const summary = clampText(input?.summary, 900);

  if (!VALID_TARGET_KINDS.has(targetKind)) {
    throw new Error(`Invalid targetKind "${targetKind}". Expected cluster, module, or edge.`);
  }
  if (!VALID_CATEGORIES.has(category)) {
    throw new Error(`Invalid category "${category}". Expected intent, pattern, judgment, or teaching.`);
  }
  if (!targetId) throw new Error('targetId is required.');
  if (!title) throw new Error('title is required.');
  if (!summary) throw new Error('summary is required.');

  let filePath = input?.filePath ? toPosix(clampText(input.filePath, 320)) : undefined;
  let contentHash;

  if (blueprint) {
    if (targetKind === 'cluster') {
      const exists = (blueprint.clusters ?? []).some((c) => c.id === targetId);
      if (!exists) throw new Error(`Cluster "${targetId}" does not exist in the scanned blueprint.`);
    } else if (targetKind === 'module') {
      const node = (blueprint.mesoNodes ?? []).find((n) => n.id === targetId);
      if (!node) throw new Error(`Module "${targetId}" does not exist in the scanned blueprint.`);
      filePath = toPosix(node.filePath);
      contentHash = computeFileContentHash(path.join(canonical, node.filePath)) ?? undefined;
    } else if (targetKind === 'edge') {
      const hasEdge =
        (blueprint.macroEdges ?? []).some((e) => `${e.source}->${e.target}` === targetId) ||
        (blueprint.mesoEdges ?? []).some((e) => `${e.source}->${e.target}` === targetId) ||
        (blueprint.fileEdges ?? []).some((e) => `${e.source}->${e.target}` === targetId);
      if (!hasEdge) throw new Error(`Edge "${targetId}" does not exist in the scanned blueprint.`);
    }
  }

  const invariants = Array.isArray(input?.invariants)
    ? input.invariants.map((x) => clampText(x, 180)).filter(Boolean).slice(0, 6)
    : undefined;
  const patternName = input?.patternName ? clampText(input.patternName, 80) : undefined;
  const riskLevel = VALID_RISK_LEVELS.has(input?.riskLevel) ? input.riskLevel : undefined;
  const author = clampText(input?.author || 'mcp-agent', 60);
  const id = clampText(input?.id || `${targetKind}:${targetId}:${category}`, 280);

  const note = {
    id,
    targetKind,
    targetId,
    ...(filePath ? { filePath } : {}),
    category,
    title,
    summary,
    ...(invariants && invariants.length > 0 ? { invariants } : {}),
    ...(patternName ? { patternName } : {}),
    ...(riskLevel ? { riskLevel } : {}),
    author,
    updatedAt: new Date().toISOString(),
    ...(contentHash ? { contentHash } : {}),
  };

  const current = readRawOverlay(canonical);
  const nextAnnotations = current.annotations.filter((a) => a.id !== id);
  nextAnnotations.unshift(note);

  const written = writeOverlayAtomic(canonical, {
    ...current,
    annotations: nextAnnotations.slice(0, MAX_ANNOTATIONS),
  });
  const evaluated = evaluateOverlayStaleness(written, canonical, blueprint);
  const saved = evaluated.annotations.find((a) => a.id === id) ?? { ...note, stale: false };

  return { annotation: saved, overlay: evaluated };
}

/**
 * Remove overlay annotations by noteId, targetId (+ optional category), staleOnly, or clearAll.
 */
export function clearOverlayAnnotations(repoRoot, options = {}, blueprint = null) {
  const canonical = safeRealPath(repoRoot);
  const userPath = getOverlayFilePath(canonical);
  const current = loadOverlayWithStaleness(canonical, blueprint);
  const before = current.annotations.length;

  let remaining;
  if (options.clearAll) {
    remaining = [];
  } else if (options.noteId) {
    remaining = current.annotations.filter((a) => a.id !== options.noteId);
  } else if (options.staleOnly) {
    remaining = current.annotations.filter((a) => !a.stale);
  } else if (options.targetId) {
    remaining = current.annotations.filter((a) => {
      if (a.targetId !== options.targetId) return true;
      if (options.category && a.category !== options.category) return true;
      return false;
    });
  } else {
    throw new Error('Provide at least one selector: noteId, targetId, staleOnly, or clearAll.');
  }

  const removedCount = before - remaining.length;
  let finalOverlay;

  if (remaining.length === 0) {
    try {
      if (fs.existsSync(userPath)) fs.unlinkSync(userPath);
    } catch {
      // ignore if already removed
    }
    finalOverlay = emptyOverlay(canonical, userPath);
  } else {
    const written = writeOverlayAtomic(canonical, {
      ...current,
      annotations: remaining,
    });
    finalOverlay = evaluateOverlayStaleness(written, canonical, blueprint);
  }

  return { removedCount, overlay: finalOverlay };
}
