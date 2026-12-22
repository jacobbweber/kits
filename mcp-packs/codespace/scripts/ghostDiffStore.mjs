/**
 * CodeSpace 2050 — Isolated Live MCP Ghost Diff Store (H1.13 / ADR-0001)
 *
 * Pure Node.js ESM with zero external dependencies.
 * Stores pre-flight architectural Ghost Diff proposals & human Approve/Reject
 * verdicts strictly OUTSIDE the target repository so git status stays clean.
 *
 * Default storage: ~/.codespace/ghost-diffs/<repo-hash>.json
 * Override via CODESPACE_GHOST_DIR env var (used by tests & isolated QA).
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  clampText,
  getRepoHash,
  safeRealPath,
  writeJsonAtomic,
} from './storeUtils.mjs';

export const GHOST_SCHEMA_VERSION = '2050.4-ghost.1';
const MAX_PROPOSALS = 8;
const VALID_STATUSES = new Set(['pending', 'approved', 'rejected']);

export function getGhostDir() {
  if (process.env.CODESPACE_GHOST_DIR) {
    return path.resolve(process.env.CODESPACE_GHOST_DIR);
  }
  return path.join(os.homedir(), '.codespace', 'ghost-diffs');
}

export function getGhostFilePath(repoRoot) {
  return path.join(getGhostDir(), `${getRepoHash(repoRoot)}.json`);
}

function emptyStore(repoRoot, storagePath) {
  const canonical = safeRealPath(repoRoot);
  return {
    schemaVersion: GHOST_SCHEMA_VERSION,
    repoRoot: canonical,
    repoHash: getRepoHash(canonical),
    storagePath: storagePath || getGhostFilePath(canonical),
    updatedAt: new Date().toISOString(),
    proposals: [],
  };
}

function normalizeStore(parsed, repoRoot, storagePath) {
  const canonical = safeRealPath(repoRoot);
  const rawList = Array.isArray(parsed?.proposals) ? parsed.proposals : [];
  const proposals = [];
  for (const item of rawList) {
    if (!item || typeof item !== 'object') continue;
    const id = clampText(item.id, 80);
    const clusterId = clampText(item.clusterId, 120);
    const title = clampText(item.title, 100);
    if (!id || !clusterId || !title) continue;
    const status = VALID_STATUSES.has(item.status) ? item.status : 'pending';
    proposals.push({
      id,
      clusterId,
      clusterName: clampText(item.clusterName || clusterId, 120),
      title,
      summary: clampText(item.summary || '', 600),
      author: clampText(item.author || 'mcp-agent', 60),
      status,
      createdAt: typeof item.createdAt === 'string' ? item.createdAt : new Date().toISOString(),
      updatedAt: typeof item.updatedAt === 'string' ? item.updatedAt : new Date().toISOString(),
      ...(typeof item.decidedAt === 'string' ? { decidedAt: item.decidedAt } : {}),
      ...(item.humanDecisionNote ? { humanDecisionNote: clampText(item.humanDecisionNote, 400) } : {}),
      addNodes: Array.isArray(item.addNodes) ? item.addNodes : [],
      addEdges: Array.isArray(item.addEdges) ? item.addEdges : [],
      removeEdges: Array.isArray(item.removeEdges) ? item.removeEdges : [],
      verdict: item.verdict && typeof item.verdict === 'object' ? item.verdict : null,
    });
  }

  return {
    schemaVersion: GHOST_SCHEMA_VERSION,
    repoRoot: canonical,
    repoHash: getRepoHash(canonical),
    storagePath: storagePath || getGhostFilePath(canonical),
    updatedAt: typeof parsed?.updatedAt === 'string' ? parsed.updatedAt : new Date().toISOString(),
    proposals: proposals.slice(0, MAX_PROPOSALS),
  };
}

function writeStoreAtomic(repoRoot, store) {
  const filePath = getGhostFilePath(repoRoot);
  return writeJsonAtomic(filePath, {
    ...store,
    schemaVersion: GHOST_SCHEMA_VERSION,
    storagePath: filePath,
    updatedAt: new Date().toISOString(),
  });
}

export function loadGhostDiffs(repoRoot) {
  const filePath = getGhostFilePath(repoRoot);
  if (!fs.existsSync(filePath)) {
    return emptyStore(repoRoot, filePath);
  }
  try {
    const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
    return normalizeStore(parsed, repoRoot, filePath);
  } catch {
    return emptyStore(repoRoot, filePath);
  }
}

export function upsertGhostProposal(repoRoot, { proposalId, proposal, verdict }) {
  const store = loadGhostDiffs(repoRoot);
  const now = new Date().toISOString();
  const id =
    clampText(proposalId || '', 80) ||
    `gd-${crypto.randomBytes(4).toString('hex')}`;

  const existingIdx = store.proposals.findIndex((p) => p.id === id);
  const record = {
    id,
    clusterId: proposal.clusterId,
    clusterName: proposal.clusterName || proposal.clusterId,
    title: proposal.title,
    summary: proposal.summary,
    author: proposal.author || 'mcp-agent',
    status: 'pending',
    createdAt: existingIdx >= 0 ? store.proposals[existingIdx].createdAt : now,
    updatedAt: now,
    addNodes: proposal.addNodes,
    addEdges: proposal.addEdges,
    removeEdges: proposal.removeEdges,
    verdict,
  };

  if (existingIdx >= 0) {
    store.proposals[existingIdx] = record;
  } else {
    store.proposals.unshift(record);
    if (store.proposals.length > MAX_PROPOSALS) {
      store.proposals = store.proposals.slice(0, MAX_PROPOSALS);
    }
  }

  writeStoreAtomic(repoRoot, store);
  return { proposal: record, store: loadGhostDiffs(repoRoot) };
}

export function setGhostDecision(repoRoot, proposalId, decision, note) {
  if (!VALID_STATUSES.has(decision) || decision === 'pending') {
    throw new Error(`Invalid decision "${decision}". Must be "approved" or "rejected".`);
  }
  const store = loadGhostDiffs(repoRoot);
  const idx = store.proposals.findIndex((p) => p.id === proposalId);
  if (idx < 0) {
    return { updated: false, store };
  }
  const now = new Date().toISOString();
  store.proposals[idx] = {
    ...store.proposals[idx],
    status: decision,
    decidedAt: now,
    updatedAt: now,
    ...(note ? { humanDecisionNote: clampText(note, 400) } : {}),
  };
  writeStoreAtomic(repoRoot, store);
  return { updated: true, proposal: store.proposals[idx], store: loadGhostDiffs(repoRoot) };
}

export function clearGhostProposals(repoRoot, { proposalId, clearAll } = {}) {
  const store = loadGhostDiffs(repoRoot);
  const before = store.proposals.length;
  if (clearAll) {
    store.proposals = [];
  } else if (proposalId) {
    store.proposals = store.proposals.filter((p) => p.id !== proposalId);
  } else {
    throw new Error('Specify either proposalId or clearAll=true.');
  }
  const removed = before - store.proposals.length;
  writeStoreAtomic(repoRoot, store);
  return { removed, store: loadGhostDiffs(repoRoot) };
}
