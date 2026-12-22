#!/usr/bin/env node
/**
 * CodeSpace 2050 — Read-Only Localhost MCP Server (H1.2)
 * Zero native/external npm dependencies. Pure Node.js ESM over stdio JSON-RPC 2.0.
 *
 * Strictly preserves stdout purity: ONLY JSON-RPC frames write to process.stdout.
 * All diagnostics and startup notes go strictly to process.stderr.
 */

import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';
import {
  classifyMacroTierWithReason,
  classifyMesoTierWithReason,
  computeBlastRadius,
  computeConcurrencyMap,
  evaluateBoundaryCompliance,
  getDiagnosticTier,
  summarizeDiagnostics,
} from '../src/core/graphPolicy.mjs';
import {
  evaluateDiffHealth,
  simulateGhostProposal,
} from '../src/core/ghostDiffPolicy.mjs';
import {
  clearGhostProposals,
  loadGhostDiffs,
  upsertGhostProposal,
} from './ghostDiffStore.mjs';
import {
  clearOverlayAnnotations,
  loadOverlayWithStaleness,
  upsertOverlayAnnotation,
} from './overlayStore.mjs';
import { scanRepository } from './scan-repo.mjs';

const SERVER_NAME = 'codespace-mcp-server';
const SERVER_VERSION = '2050.4.0';
const SUPPORTED_PROTOCOLS = new Set(['2024-11-05', '2025-03-26']);
const DEFAULT_PROTOCOL = '2025-03-26';
const CHARACTER_LIMIT = 25_000;

const READ_ONLY_ANNOTATIONS = {
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: false,
};

function toPosix(p) {
  return String(p || '').replace(/\\/g, '/');
}

function truncateText(text, limit = CHARACTER_LIMIT, hint = '') {
  if (text.length <= limit) return text;
  const suffix = `\n\n[Truncated at ${limit.toLocaleString()} chars (original ${text.length.toLocaleString()} chars). ${hint || 'Narrow your filter or reduce limit to inspect more.'}]`;
  const budget = Math.max(200, limit - suffix.length);
  const cut = text.lastIndexOf('\n', budget);
  const head = cut > budget * 0.6 ? text.slice(0, cut) : text.slice(0, budget);
  return `${head}${suffix}`;
}

function parseIntClamped(value, fallback, min, max) {
  if (value === undefined || value === null) return fallback;
  const n = Number(value);
  if (!Number.isFinite(n) || !Number.isInteger(n)) return fallback;
  return Math.max(min, Math.min(max, n));
}

function parseLineCountFallback(node) {
  if (typeof node?.lineCount === 'number' && Number.isFinite(node.lineCount)) {
    return node.lineCount;
  }
  const m = String(node?.throughput ?? node?.metrics?.throughput ?? '').match(/^(\d+)/);
  return m ? Number(m[1]) : 0;
}

function getLanguage(node) {
  return String(node?.contractJson?.language || 'unknown');
}

function getExports(node) {
  return Array.isArray(node?.contractJson?.exports)
    ? node.contractJson.exports.map(String)
    : [];
}

function parseCliArgs(argv) {
  const opts = {
    dir: process.env.CODESPACE_REPO_DIR || process.cwd(),
    allowAnyDir: process.env.CODESPACE_MCP_ALLOW_ANY_DIR === '1',
    hostTools: process.env.CODESPACE_MCP_HOST_TOOLS === '1',
  };

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if ((arg === '--dir' || arg === '--root') && i + 1 < argv.length) {
      opts.dir = argv[++i];
    } else if (arg.startsWith('--dir=')) {
      opts.dir = arg.slice('--dir='.length);
    } else if (arg.startsWith('--root=')) {
      opts.dir = arg.slice('--root='.length);
    } else if (arg === '--allow-any-dir') {
      opts.allowAnyDir = true;
    } else if (arg === '--host-tools') {
      opts.hostTools = true;
    } else if (arg.startsWith('--')) {
      process.stderr.write(
        `[codespace-mcp] Error: unknown CLI flag "${arg}". Supported: --dir <path>, --root <path>, --allow-any-dir, --host-tools\n`
      );
      process.exit(1);
    }
  }

  return {
    rootDir: path.resolve(opts.dir),
    allowAnyDir: opts.allowAnyDir,
    hostTools: opts.hostTools,
  };
}

function isWithinRoot(candidatePath, rootDir) {
  const rel = path.relative(rootDir, candidatePath);
  return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
}

function buildSnapshotIndex(blueprint, dir, hostTools, scannedAt) {
  const clusterById = new Map();
  for (const c of blueprint.clusters) clusterById.set(c.id, c);

  const mesoById = new Map();
  const mesoByPathLower = new Map();
  const mesoByBaseLower = new Map();
  for (const n of blueprint.mesoNodes) {
    mesoById.set(n.id, n);
    mesoByPathLower.set(toPosix(n.filePath).toLowerCase(), n);
    const bLower = String(n.name || '').toLowerCase();
    if (!mesoByBaseLower.has(bLower)) mesoByBaseLower.set(bLower, []);
    mesoByBaseLower.get(bLower).push(n);
  }

  const fileEdges = Array.isArray(blueprint.fileEdges)
    ? blueprint.fileEdges
    : (blueprint.mesoEdges ?? []).map((e) => ({
        source: e.source,
        target: e.target,
        sourceClusterId: e.clusterId ?? mesoById.get(e.source)?.clusterId ?? '',
        targetClusterId: e.clusterId ?? mesoById.get(e.target)?.clusterId ?? '',
        isCycle: Boolean(e.isCycle),
      }));

  const inEdgesByNode = new Map();
  const outEdgesByNode = new Map();
  for (const n of blueprint.mesoNodes) {
    inEdgesByNode.set(n.id, []);
    outEdgesByNode.set(n.id, []);
  }
  for (const e of fileEdges) {
    if (outEdgesByNode.has(e.source) && mesoById.has(e.target)) {
      outEdgesByNode.get(e.source).push(e);
    }
    if (inEdgesByNode.has(e.target) && mesoById.has(e.source)) {
      inEdgesByNode.get(e.target).push(e);
    }
  }

  const macroInByCluster = new Map();
  const macroOutByCluster = new Map();
  for (const c of blueprint.clusters) {
    macroInByCluster.set(c.id, 0);
    macroOutByCluster.set(c.id, 0);
  }
  for (const e of blueprint.macroEdges ?? []) {
    if (macroOutByCluster.has(e.source)) {
      macroOutByCluster.set(e.source, macroOutByCluster.get(e.source) + 1);
    }
    if (macroInByCluster.has(e.target)) {
      macroInByCluster.set(e.target, macroInByCluster.get(e.target) + 1);
    }
  }

  return {
    dir,
    hostTools,
    scannedAt,
    blueprint,
    clusterById,
    mesoById,
    mesoByPathLower,
    mesoByBaseLower,
    fileEdges,
    inEdgesByNode,
    outEdgesByNode,
    macroInByCluster,
    macroOutByCluster,
  };
}

function resolveClusterTarget(snapshot, rawTarget) {
  const q = String(rawTarget || '').trim();
  if (!q) return { error: 'Missing required parameter `target`.' };
  const exact = snapshot.clusterById.get(q);
  if (exact) return { cluster: exact };

  const qLower = q.toLowerCase();
  const byLower = snapshot.blueprint.clusters.filter(
    (c) => c.id.toLowerCase() === qLower || c.name.toLowerCase() === qLower
  );
  if (byLower.length === 1) return { cluster: byLower[0] };

  const candidates = snapshot.blueprint.clusters
    .filter((c) => c.id.toLowerCase().includes(qLower) || c.name.toLowerCase().includes(qLower))
    .slice(0, 5)
    .map((c) => c.id);
  const hintList = candidates.length
    ? candidates
    : snapshot.blueprint.clusters.slice(0, 8).map((c) => c.id);
  return {
    error: `Cluster "${q}" not found. Valid cluster IDs include: ${hintList.join(', ')}.`,
  };
}

function resolveModuleTarget(snapshot, rawTarget) {
  const q = String(rawTarget || '').trim();
  if (!q) return { error: 'Missing required parameter `target`.' };

  const byId = snapshot.mesoById.get(q);
  if (byId) return { node: byId };

  const norm = toPosix(q).replace(/^\.\//, '').toLowerCase();
  const byPath = snapshot.mesoByPathLower.get(norm);
  if (byPath) return { node: byPath };

  const baseMatches = snapshot.mesoByBaseLower.get(path.posix.basename(norm)) ?? [];
  if (baseMatches.length === 1) return { node: baseMatches[0] };
  if (baseMatches.length > 1) {
    return {
      error: `Ambiguous module name "${q}" (${baseMatches.length} matches). Pass an exact filePath: ${baseMatches
        .slice(0, 5)
        .map((n) => n.filePath)
        .join(', ')}.`,
    };
  }

  const partial = snapshot.blueprint.mesoNodes
    .filter(
      (n) =>
        n.id.toLowerCase().includes(norm) ||
        toPosix(n.filePath).toLowerCase().includes(norm) ||
        n.name.toLowerCase().includes(norm)
    )
    .slice(0, 5)
    .map((n) => n.filePath);

  return {
    error: partial.length
      ? `Module "${q}" not found. Did you mean one of: ${partial.join(', ')}?`
      : `Module "${q}" not found. Call codespace_list_modules to discover valid filePath or id values.`,
  };
}

const TOOL_DEFINITIONS = [
  {
    name: 'codespace_get_overview',
    description:
      'Scan or read the cached deterministic repository topology summary: language counts, clusters (hubs) sorted by coupling/size, diagnostic tier totals (error/anomaly/lint), and macro cross-cluster dependency edges.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        dir: {
          type: 'string',
          description: 'Optional repo path (must match configured root unless --allow-any-dir is enabled).',
        },
        rescan: {
          type: 'boolean',
          description: 'Force a fresh deterministic repository scan instead of reusing the cached snapshot.',
        },
        host_tools: {
          type: 'boolean',
          description: 'Enable opt-in host CLI diagnostics (dotnet/tsc/pwsh/ruff) when installed.',
        },
        response_format: {
          type: 'string',
          enum: ['markdown', 'json'],
          description: 'Output format: concise markdown (default) or structured json.',
        },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_list_modules',
    description:
      'List and filter scanned source modules with pagination, showing cluster, architectural role (kind), language, lineCount, top exports, incoming/outgoing degree, and diagnostic counts.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        cluster_id: { type: 'string', description: 'Filter modules belonging to this cluster ID.' },
        kind: {
          type: 'string',
          enum: ['data_model', 'contract', 'logic_core', 'agent_worker'],
          description: 'Filter by architectural role (agent_worker = Coordinator).',
        },
        language: { type: 'string', description: 'Filter by language (e.g. typescript, python, csharp, powershell, cpp).' },
        diagnostic_tier: {
          type: 'string',
          enum: ['error', 'anomaly', 'lint'],
          description: 'Filter to modules having at least one diagnostic in this tier.',
        },
        query: { type: 'string', description: 'Case-insensitive substring match against module id, name, or filePath.' },
        limit: { type: 'integer', minimum: 1, maximum: 100, description: 'Max modules to return (default 25, max 100).' },
        offset: { type: 'integer', minimum: 0, description: 'Pagination offset (default 0).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_get_module',
    description:
      'Inspect a single module in depth: metadata, architectural tier, exports, TypeScript-style contract summary, full cross-cluster incoming callers and outgoing dependencies, grouped diagnostics, AST steps, and optional source snippet.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      required: ['target'],
      properties: {
        target: { type: 'string', description: 'Module id, relative filePath (e.g. src/types/graph.ts), or unique basename.' },
        include_source: { type: 'boolean', description: 'Include scanned sourceCode snippet (default false).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_get_blast_radius',
    description:
      'Compute dependency blast radius over macro clusters or meso files using CodeSpace’s shared Core/Policy BFS engine. hop1/hop2 list callers that break when the target changes; upstream lists dependencies the target relies on.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      required: ['scope', 'target'],
      properties: {
        scope: {
          type: 'string',
          enum: ['macro', 'meso'],
          description: 'Graph scope: macro (clusters) or meso (modules/files).',
        },
        target: {
          type: 'string',
          description: 'Cluster id/name for macro scope, or module id/filePath/basename for meso scope.',
        },
        cluster_only: {
          type: 'boolean',
          description: 'For meso scope only: restrict blast radius to edges inside the target module’s cluster (default false).',
        },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_get_coupling_and_boundaries',
    description:
      'Analyze static fan-in/fan-out coupling roles and read-only Core/Contract/Adapter boundary compliance violations using CodeSpace’s shared Core/Policy engine (never emits simulated demo metrics).',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      required: ['scope'],
      properties: {
        scope: { type: 'string', enum: ['macro', 'meso'], description: 'Analysis scope: macro (clusters) or meso (one cluster).' },
        cluster_id: {
          type: 'string',
          description: 'Required when scope is "meso": cluster ID to evaluate.',
        },
        top_k: { type: 'integer', minimum: 1, maximum: 50, description: 'Number of highest-coupling items to return (default 15).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_get_diagnostics',
    description:
      'List deterministic diagnostics ordered error -> anomaly (cycles, unwired modules, broken imports) -> lint warnings with pagination, plus circular dependency edge pairs.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        cluster_id: { type: 'string', description: 'Filter diagnostics to modules inside this cluster ID.' },
        tier: { type: 'string', enum: ['error', 'anomaly', 'lint'], description: 'Filter by diagnostic tier.' },
        rule: { type: 'string', description: 'Filter by rule id substring (e.g. graph/circular-dependency, ts/type-escape).' },
        limit: { type: 'integer', minimum: 1, maximum: 100, description: 'Max diagnostics to return (default 40, max 100).' },
        offset: { type: 'integer', minimum: 0, description: 'Pagination offset (default 0).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_get_overlay',
    description:
      'Read optional AI Semantic Overlay notes (ADR-0001) isolated from deterministic blueprint structure, including live content-hash staleness status.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        target: { type: 'string', description: 'Optional cluster/module id, filePath, basename, or edge key (source->target).' },
        target_kind: { type: 'string', enum: ['cluster', 'module', 'edge'], description: 'Filter by target kind.' },
        category: { type: 'string', enum: ['intent', 'pattern', 'judgment', 'teaching'], description: 'Filter by annotation category.' },
        include_stale: { type: 'boolean', description: 'Include stale annotations whose source file changed (default true).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_upsert_overlay_note',
    description:
      'Write or update an isolated AI Semantic Overlay note keyed to a verified deterministic cluster, module, or edge ID (ADR-0001). Rejects unknown/hallucinated targets and stamps a live content hash for staleness detection.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      required: ['target_kind', 'target', 'category', 'title', 'summary'],
      properties: {
        target_kind: { type: 'string', enum: ['cluster', 'module', 'edge'], description: 'Deterministic entity kind.' },
        target: { type: 'string', description: 'Existing cluster id/name, module id/filePath/basename, or edge key (source->target).' },
        category: { type: 'string', enum: ['intent', 'pattern', 'judgment', 'teaching'], description: 'Note category.' },
        title: { type: 'string', description: 'Concise headline (<= 120 chars).' },
        summary: { type: 'string', description: 'Plain-English rationale, pattern explanation, or judgment (<= 900 chars).' },
        invariants: { type: 'array', items: { type: 'string' }, description: 'Optional key invariants that must remain true (<= 6 items).' },
        pattern_name: { type: 'string', description: 'Optional named pattern (e.g. Strategy, Observer, Repository).' },
        risk_level: { type: 'string', enum: ['info', 'watch', 'high'], description: 'Optional attention level.' },
        author: { type: 'string', description: 'Agent/model label displayed on the AI NOTE badge (default mcp-agent).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'codespace_clear_overlay',
    description:
      'Remove AI Semantic Overlay notes by note_id, target (+ optional category), stale_only, or clear_all. Requires at least one selector.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        note_id: { type: 'string', description: 'Exact annotation id to remove.' },
        target: { type: 'string', description: 'Cluster/module id, filePath, basename, or edge key whose notes should be removed.' },
        category: { type: 'string', enum: ['intent', 'pattern', 'judgment', 'teaching'], description: 'Optional category filter when clearing by target.' },
        stale_only: { type: 'boolean', description: 'Remove only annotations whose source file changed or vanished.' },
        clear_all: { type: 'boolean', description: 'Remove all overlay annotations for this repository.' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: {
      readOnlyHint: false,
      destructiveHint: true,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'codespace_check_diff_health',
    description:
      'Deterministic architectural health gate over the live git diff (or full repo when working tree is clean). Flags blocking L1 cluster cycles, L2 Core->Adapter boundary leaks, syntax/import errors, god modules, and untested high-caller hubs.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        rescan: { type: 'boolean', description: 'Force fresh disk scan before checking (default true).' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_propose_ghost_diff',
    description:
      'Pre-flight a structural refactor or new module in memory using CodeSpace’s real graphPolicy engine BEFORE editing disk files. Returns exact Before->After cycle, boundary compliance, and blast-radius verdicts, and saves the proposal to isolated Ghost Diff storage for live 3D human Approve/Reject.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      required: ['cluster_id', 'title', 'summary'],
      properties: {
        cluster_id: { type: 'string', description: 'Target cluster ID or name.' },
        title: { type: 'string', description: 'Short proposal headline (<= 100 chars).' },
        summary: { type: 'string', description: 'Plain-English rationale (<= 600 chars).' },
        proposal_id: { type: 'string', description: 'Optional stable proposal id to update in place.' },
        author: { type: 'string', description: 'Agent/model label (default mcp-agent).' },
        add_nodes: {
          type: 'array',
          description: 'Proposed new modules (0..8). Each needs name, file_path, and kind (data_model|contract|logic_core|agent_worker).',
          items: { type: 'object' },
        },
        add_edges: {
          type: 'array',
          description: 'Proposed dependency edges ({ source, target, label? }) using real or proposed ids/filePaths/unique names.',
          items: { type: 'object' },
        },
        remove_edges: {
          type: 'array',
          description: 'Existing dependency edges ({ source, target }) proposed for removal.',
          items: { type: 'object' },
        },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'codespace_get_ghost_diffs',
    description:
      'Read active live MCP Ghost Diff proposals and human Approve/Reject decisions (+ notes) from isolated cache storage.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        proposal_id: { type: 'string', description: 'Optional exact proposal ID filter.' },
        status: { type: 'string', enum: ['pending', 'approved', 'rejected'], description: 'Optional decision status filter.' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: READ_ONLY_ANNOTATIONS,
  },
  {
    name: 'codespace_clear_ghost_diff',
    description:
      'Remove live MCP Ghost Diff proposals from isolated cache storage by proposal_id or clear_all=true.',
    inputSchema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        proposal_id: { type: 'string', description: 'Exact proposal ID to remove.' },
        clear_all: { type: 'boolean', description: 'Remove all Ghost Diff proposals for this repo.' },
        dir: { type: 'string', description: 'Optional repo path override (subject to root lock).' },
        response_format: { type: 'string', enum: ['markdown', 'json'], description: 'Output format (default markdown).' },
      },
    },
    annotations: {
      readOnlyHint: false,
      destructiveHint: true,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
];

function toolOk(text) {
  return { content: [{ type: 'text', text }] };
}

function toolErr(message) {
  return { content: [{ type: 'text', text: message }], isError: true };
}

function formatPayload(data, format, mdBuilder, truncateHint) {
  if (format === 'json') {
    const raw = JSON.stringify(data, null, 2);
    return toolOk(truncateText(raw, CHARACTER_LIMIT, truncateHint));
  }
  return toolOk(truncateText(mdBuilder(), CHARACTER_LIMIT, truncateHint));
}

export function createMcpHandler(rawConfig = {}) {
  const rootDir = path.resolve(rawConfig.rootDir || process.cwd());
  const allowAnyDir = Boolean(rawConfig.allowAnyDir);
  const defaultHostTools = Boolean(rawConfig.hostTools);
  const cache = new Map();

  function getSnapshot(args = {}) {
    const requestedDir = args.dir ? path.resolve(String(args.dir)) : rootDir;
    if (!allowAnyDir && !isWithinRoot(requestedDir, rootDir)) {
      return {
        error: `Directory "${requestedDir}" is outside the locked MCP root "${rootDir}". Start the server with --dir "${requestedDir}" or --allow-any-dir.`,
      };
    }
    if (!fs.existsSync(requestedDir) || !fs.statSync(requestedDir).isDirectory()) {
      return { error: `Directory "${requestedDir}" does not exist or is not a directory.` };
    }

    const hostTools =
      typeof args.host_tools === 'boolean' ? args.host_tools : defaultHostTools;
    const key = `${requestedDir.toLowerCase()}::${hostTools ? 'ht1' : 'ht0'}`;
    if (!args.rescan && cache.has(key)) {
      return { snapshot: cache.get(key) };
    }

    const blueprint = scanRepository(requestedDir, { hostTools });
    const snapshot = buildSnapshotIndex(
      blueprint,
      requestedDir,
      hostTools,
      new Date().toISOString()
    );
    cache.set(key, snapshot);
    return { snapshot };
  }

  function validateAllowedKeys(toolDef, args) {
    const props = toolDef.inputSchema?.properties ?? {};
    const allowed = new Set(Object.keys(props));
    const unknown = Object.keys(args).filter((k) => !allowed.has(k));
    if (unknown.length > 0) {
      return `Unknown parameter(s) for ${toolDef.name}: ${unknown.join(', ')}. Allowed: ${Array.from(allowed).join(', ')}.`;
    }
    const req = toolDef.inputSchema?.required ?? [];
    const missing = req.filter((k) => args[k] === undefined || args[k] === null || args[k] === '');
    if (missing.length > 0) {
      return `Missing required parameter(s) for ${toolDef.name}: ${missing.join(', ')}.`;
    }
    return null;
  }

  function callTool(name, rawArgs) {
    const toolDef = TOOL_DEFINITIONS.find((t) => t.name === name);
    if (!toolDef) {
      return toolErr(
        `Unknown tool "${name}". Available tools: ${TOOL_DEFINITIONS.map((t) => t.name).join(', ')}.`
      );
    }

    const args = rawArgs && typeof rawArgs === 'object' && !Array.isArray(rawArgs) ? rawArgs : {};
    const validationError = validateAllowedKeys(toolDef, args);
    if (validationError) return toolErr(validationError);

    const format = args.response_format === 'json' ? 'json' : 'markdown';
    const effectiveArgs =
      name === 'codespace_check_diff_health' && typeof args.rescan !== 'boolean'
        ? { ...args, rescan: true }
        : args;
    const { snapshot, error } = getSnapshot(effectiveArgs);
    if (error) return toolErr(error);

    const bp = snapshot.blueprint;

    switch (name) {
      case 'codespace_get_overview': {
        const languageCounts = {};
        let totalErrors = 0;
        let totalAnomalies = 0;
        let totalLints = 0;
        for (const n of bp.mesoNodes) {
          const lang = getLanguage(n);
          languageCounts[lang] = (languageCounts[lang] ?? 0) + 1;
          const ds = summarizeDiagnostics(n.lintDiagnostics ?? []);
          totalErrors += ds.errors.length;
          totalAnomalies += ds.anomalies.length;
          totalLints += ds.lints.length;
        }

        const clusters = bp.clusters
          .map((c) => {
            const inDegree = snapshot.macroInByCluster.get(c.id) ?? 0;
            const outDegree = snapshot.macroOutByCluster.get(c.id) ?? 0;
            return {
              id: c.id,
              name: c.name,
              kind: c.kind,
              moduleCount: c.moduleCount,
              lineCount: parseLineCountFallback(c),
              inDegree,
              outDegree,
              status: c.status,
            };
          })
          .sort(
            (a, b) =>
              b.inDegree + b.outDegree - (a.inDegree + a.outDegree) ||
              b.moduleCount - a.moduleCount
          );

        const macroEdges = (bp.macroEdges ?? []).map((e) => ({
          source: e.source,
          target: e.target,
          protocol: e.protocol,
          ...(e.isCycle ? { isCycle: true } : {}),
        }));

        const data = {
          project: bp.project,
          dir: snapshot.dir,
          scannedAt: snapshot.scannedAt,
          hostTools: snapshot.hostTools,
          totals: {
            clusters: bp.clusters.length,
            macroEdges: macroEdges.length,
            modules: bp.mesoNodes.length,
            fileEdges: snapshot.fileEdges.length,
          },
          diagnostics: {
            error: totalErrors,
            anomaly: totalAnomalies,
            lint: totalLints,
          },
          ...(bp.seamSummary ? { seamSummary: bp.seamSummary } : {}),
          languages: languageCounts,
          clusters,
          macroEdges,
        };

        return formatPayload(
          data,
          format,
          () => {
            const langLine = Object.entries(languageCounts)
              .sort((a, b) => b[1] - a[1])
              .map(([k, v]) => `${k}:${v}`)
              .join(', ');
            const lines = [
              `# ${bp.project} — CodeSpace Overview`,
              `- **Path:** \`${snapshot.dir}\``,
              `- **Scanned:** ${snapshot.scannedAt}${snapshot.hostTools ? ' (host tools enabled)' : ''}`,
              `- **Totals:** ${data.totals.clusters} clusters · ${data.totals.macroEdges} macro edges · ${data.totals.modules} modules · ${data.totals.fileEdges} file edges`,
              `- **Diagnostics:** ${totalErrors} ERR · ${totalAnomalies} GRAPH · ${totalLints} LINT`,
              ...(bp.seamSummary
                ? [
                    `- **External I/O:** ${bp.seamSummary.externalIoNodeCount} module(s) (${
                      Object.entries(bp.seamSummary.externalIoCounts ?? {})
                        .map(([k, v]) => `${k}:${v}`)
                        .join(', ') || 'none'
                    })`,
                    `- **Test Coverage:** ${bp.seamSummary.testedProdFiles}/${bp.seamSummary.totalProdFiles} prod reached (${bp.seamSummary.directlyTestedProdFiles} direct, ${bp.seamSummary.totalTestFiles} test file(s), ${bp.seamSummary.untestedHighFanInCount} untested high-caller hub(s))`,
                    ...(bp.seamSummary.frontend
                      ? [
                          `- **Frontend Seams:** ${bp.seamSummary.frontend.totalFrontendNodes} module(s) (${bp.seamSummary.frontend.routeCount} route(s), ${bp.seamSummary.frontend.stateOwnerCount} state owner(s), ${bp.seamSummary.frontend.apiClientCount} API client(s))${
                            bp.seamSummary.frontend.uniqueApiEndpoints.length
                              ? ` · endpoints: ${bp.seamSummary.frontend.uniqueApiEndpoints.slice(0, 6).join(', ')}`
                              : ''
                          }`,
                        ]
                      : []),
                    ...(bp.seamSummary.database
                      ? [
                          `- **Database Seams:** ${bp.seamSummary.database.totalDbNodes} module(s) (${bp.seamSummary.database.schemaCount} schema, ${bp.seamSummary.database.migrationCount} migration, ${bp.seamSummary.database.queryOwnerCount} query owner)${
                            bp.seamSummary.database.tables.length
                              ? ` · tables: ${bp.seamSummary.database.tables.slice(0, 8).join(', ')}`
                              : ''
                          }`,
                        ]
                      : []),
                    ...(bp.seamSummary.auth
                      ? [
                          `- **Auth / Trust Boundaries:** ${bp.seamSummary.auth.totalAuthNodes} module(s) (${bp.seamSummary.auth.guardCount} guard, ${bp.seamSummary.auth.tokenSessionCount} token/session, ${bp.seamSummary.auth.rbacCount} rbac, ${bp.seamSummary.auth.secretVaultCount} vault)`,
                        ]
                      : []),
                    ...(bp.seamSummary.smells
                      ? [
                          `- **Arch Smells:** ${bp.seamSummary.smells.totalSmellNodes} module(s) (${bp.seamSummary.smells.godModuleCount} god, ${bp.seamSummary.smells.passThroughCount} pass-through, ${bp.seamSummary.smells.boundaryLeakCount} boundary leak)`,
                        ]
                      : []),
                    ...(bp.seamSummary.bridges?.length
                      ? [
                          `- **HTTP Wire Bridges:** ${bp.seamSummary.bridges.length} cross-stack link(s) (${bp.seamSummary.bridges
                            .slice(0, 5)
                            .map((b) => `${b.sourceClusterId}→${b.targetClusterId} ${b.endpoint}`)
                            .join(', ')})`,
                        ]
                      : []),
                    ...(bp.seamSummary.interfaceSummary
                      ? [
                          `- **Interface Wiring:** ${bp.seamSummary.interfaceSummary.satisfiedContracts}/${bp.seamSummary.interfaceSummary.totalContracts} contract(s) satisfied (${bp.seamSummary.interfaceSummary.implementationLinks} implementation link(s))`,
                        ]
                      : []),
                    ...(bp.seamSummary.events
                      ? [
                          `- **Event Bus Links:** ${bp.seamSummary.events.totalEventLinks} link(s) across ${bp.seamSummary.events.uniqueEvents.length} custom event(s)`,
                        ]
                      : []),
                    ...(bp.seamSummary.hotspots
                      ? [
                          `- **Churn Hotspots (90d):** ${bp.seamSummary.hotspots.totalHotspots} module(s) (${bp.seamSummary.hotspots.criticalCount} critical)`,
                        ]
                      : []),
                  ]
                : []),
              `- **Languages:** ${langLine || 'none'}`,
              '',
              '## Clusters (sorted by coupling)',
              '| Cluster ID | Kind | Modules | LOC | In | Out | Status |',
              '| :--- | :--- | ---: | ---: | ---: | ---: | :--- |',
              ...clusters.map(
                (c) =>
                  `| \`${c.id}\` | ${c.kind} | ${c.moduleCount} | ${c.lineCount} | ${c.inDegree} | ${c.outDegree} | ${c.status} |`
              ),
            ];
            if (macroEdges.length > 0) {
              const shown = macroEdges.slice(0, 60);
              lines.push('', '## Macro Edges');
              for (const e of shown) {
                lines.push(
                  `- \`${e.source}\` → \`${e.target}\` (${e.protocol})${e.isCycle ? ' **[CYCLE]**' : ''}`
                );
              }
              if (macroEdges.length > shown.length) {
                lines.push(`- …and ${macroEdges.length - shown.length} more macro edge(s).`);
              }
            }
            return lines.join('\n');
          },
          'Call codespace_list_modules with cluster_id to drill into one cluster.'
        );
      }

      case 'codespace_list_modules': {
        const limit = parseIntClamped(args.limit, 25, 1, 100);
        const offset = parseIntClamped(args.offset, 0, 0, 100_000);
        const q = String(args.query || '').trim().toLowerCase();
        const langFilter = String(args.language || '').trim().toLowerCase();

        if (args.cluster_id && !snapshot.clusterById.has(args.cluster_id)) {
          const valid = bp.clusters.slice(0, 10).map((c) => c.id).join(', ');
          return toolErr(`Unknown cluster_id "${args.cluster_id}". Valid cluster IDs include: ${valid}.`);
        }

        const filtered = bp.mesoNodes.filter((n) => {
          if (args.cluster_id && n.clusterId !== args.cluster_id) return false;
          if (args.kind && n.kind !== args.kind) return false;
          if (langFilter && getLanguage(n).toLowerCase() !== langFilter) return false;
          if (q) {
            const hay = `${n.id} ${n.name} ${toPosix(n.filePath)}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          if (args.diagnostic_tier) {
            const ds = summarizeDiagnostics(n.lintDiagnostics ?? []);
            if (args.diagnostic_tier === 'error' && ds.errors.length === 0) return false;
            if (args.diagnostic_tier === 'anomaly' && ds.anomalies.length === 0) return false;
            if (args.diagnostic_tier === 'lint' && ds.lints.length === 0) return false;
          }
          return true;
        });

        const page = filtered.slice(offset, offset + limit).map((n) => {
          const ds = summarizeDiagnostics(n.lintDiagnostics ?? []);
          const exportsList = getExports(n);
          return {
            id: n.id,
            name: n.name,
            filePath: toPosix(n.filePath),
            clusterId: n.clusterId,
            kind: n.kind,
            language: getLanguage(n),
            lineCount: parseLineCountFallback(n),
            exports: exportsList.slice(0, 12),
            inDegree: (snapshot.inEdgesByNode.get(n.id) ?? []).length,
            outDegree: (snapshot.outEdgesByNode.get(n.id) ?? []).length,
            diagnostics: {
              error: ds.errors.length,
              anomaly: ds.anomalies.length,
              lint: ds.lints.length,
            },
          };
        });

        const hasMore = offset + page.length < filtered.length;
        const data = {
          total: filtered.length,
          count: page.length,
          offset,
          has_more: hasMore,
          next_offset: hasMore ? offset + page.length : null,
          modules: page,
        };

        return formatPayload(
          data,
          format,
          () => {
            const lines = [
              `# Modules (${page.length} of ${filtered.length}, offset=${offset}${hasMore ? `, next_offset=${data.next_offset}` : ''})`,
              '| Module | Cluster | Kind | Lang | LOC | In/Out | ERR/GRAPH/LINT | Exports |',
              '| :--- | :--- | :--- | :--- | ---: | :---: | :---: | :--- |',
              ...page.map((m) => {
                const exp = m.exports.slice(0, 4).join(', ');
                return `| \`${m.filePath}\` | \`${m.clusterId}\` | ${m.kind} | ${m.language} | ${m.lineCount} | ${m.inDegree}/${m.outDegree} | ${m.diagnostics.error}/${m.diagnostics.anomaly}/${m.diagnostics.lint} | ${exp || '—'} |`;
              }),
            ];
            if (hasMore) {
              lines.push('', `Pass \`offset=${data.next_offset}\` to inspect the next page.`);
            }
            return lines.join('\n');
          },
          'Pass a narrower cluster_id, query, or smaller limit.'
        );
      }

      case 'codespace_get_module': {
        const res = resolveModuleTarget(snapshot, args.target);
        if (res.error) return toolErr(res.error);
        const node = res.node;

        const incoming = (snapshot.inEdgesByNode.get(node.id) ?? []).map((e) => {
          const src = snapshot.mesoById.get(e.source);
          return {
            id: e.source,
            name: src?.name ?? e.source,
            filePath: toPosix(src?.filePath ?? ''),
            clusterId: src?.clusterId ?? e.sourceClusterId,
            ...(e.isLazy ? { isLazy: true } : {}),
            ...(e.isCycle ? { isCycle: true } : {}),
          };
        });
        const outgoing = (snapshot.outEdgesByNode.get(node.id) ?? []).map((e) => {
          const dst = snapshot.mesoById.get(e.target);
          return {
            id: e.target,
            name: dst?.name ?? e.target,
            filePath: toPosix(dst?.filePath ?? ''),
            clusterId: dst?.clusterId ?? e.targetClusterId,
            ...(e.isLazy ? { isLazy: true } : {}),
            ...(e.isCycle ? { isCycle: true } : {}),
          };
        });

        const ds = summarizeDiagnostics(node.lintDiagnostics ?? []);
        const tierInfo = classifyMesoTierWithReason(node);
        const data = {
          id: node.id,
          name: node.name,
          filePath: toPosix(node.filePath),
          clusterId: node.clusterId,
          kind: node.kind,
          tier: tierInfo.tier,
          tierReason: tierInfo.reason,
          language: getLanguage(node),
          lineCount: parseLineCountFallback(node),
          status: node.status,
          exports: getExports(node),
          ...(Array.isArray(node.externalIo) && node.externalIo.length > 0
            ? { externalIo: node.externalIo }
            : {}),
          ...(node.frontendSeam ? { frontendSeam: node.frontendSeam } : {}),
          ...(node.dbSeam ? { dbSeam: node.dbSeam } : {}),
          ...(node.authSeam ? { authSeam: node.authSeam } : {}),
          ...(node.archSmells?.length ? { archSmells: node.archSmells } : {}),
          ...(node.backendRoutes ? { backendRoutes: node.backendRoutes } : {}),
          ...(node.interfaceWiring ? { interfaceWiring: node.interfaceWiring } : {}),
          ...(node.churnHotspot ? { churnHotspot: node.churnHotspot } : {}),
          ...(node.eventBus ? { eventBus: node.eventBus } : {}),
          ...(node.testCoverage ? { testCoverage: node.testCoverage } : {}),
          contractTs: node.contractTs,
          incoming,
          outgoing,
          diagnostics: {
            error: ds.errors.map((d) => ({ line: d.line, rule: d.rule, message: d.message })),
            anomaly: ds.anomalies.map((d) => ({ line: d.line, rule: d.rule, message: d.message })),
            lint: ds.lints.map((d) => ({ line: d.line, rule: d.rule, message: d.message })),
          },
          ast: {
            functionName: node.ast?.functionName ?? '',
            steps: (node.ast?.nodes ?? []).map((a) => ({
              label: a.label,
              detail: a.detail,
              codeLines: a.codeLines,
              status: a.status,
            })),
          },
          ...(args.include_source ? { sourceCode: node.sourceCode } : {}),
        };

        return formatPayload(
          data,
          format,
          () => {
            const lines = [
              `# \`${data.filePath}\``,
              `- **ID:** \`${data.id}\` · **Cluster:** \`${data.clusterId}\` · **Kind:** ${data.kind} · **Tier:** ${data.tier} (${data.tierReason})`,
              `- **Language:** ${data.language} · **LOC:** ${data.lineCount} · **Status:** ${data.status}`,
              `- **Exports (${data.exports.length}):** ${data.exports.slice(0, 20).join(', ') || 'none'}`,
              ...(data.externalIo?.length
                ? [`- **External I/O:** ${data.externalIo.join(', ')}`]
                : []),
              ...(data.frontendSeam
                ? [
                    `- **Frontend Seam:** ${data.frontendSeam.roles.join(', ')}${
                      data.frontendSeam.routes?.length
                        ? ` · routes: ${data.frontendSeam.routes.join(', ')}`
                        : ''
                    }${
                      data.frontendSeam.stateStores?.length
                        ? ` · state: ${data.frontendSeam.stateStores.join(', ')}`
                        : ''
                    }${
                      data.frontendSeam.apiEndpoints?.length
                        ? ` · endpoints: ${data.frontendSeam.apiEndpoints.slice(0, 8).join(', ')}`
                        : ''
                    }`,
                  ]
                : []),
              ...(data.dbSeam
                ? [
                    `- **Database Seam:** ${data.dbSeam.roles.join(', ')}${
                      data.dbSeam.operations?.length ? ` · ops: ${data.dbSeam.operations.join(', ')}` : ''
                    }${
                      data.dbSeam.tables?.length ? ` · tables: ${data.dbSeam.tables.join(', ')}` : ''
                    }`,
                  ]
                : []),
              ...(data.authSeam
                ? [
                    `- **Auth / Trust:** ${data.authSeam.roles.join(', ')}${
                      data.authSeam.mechanisms?.length
                        ? ` · mechanisms: ${data.authSeam.mechanisms.join(', ')}`
                        : ''
                    }`,
                  ]
                : []),
              ...(data.archSmells?.length
                ? [`- **Arch Smells:** ${data.archSmells.join(', ')}`]
                : []),
              ...(data.churnHotspot
                ? [
                    `- **Churn Hotspot (90d):** score ${data.churnHotspot.score}/100 (${data.churnHotspot.level}) · ${data.churnHotspot.commits90d} commits · ${data.churnHotspot.linesChanged90d} lines changed`,
                  ]
                : []),
              ...(data.eventBus
                ? [
                    `- **Event Bus:**${data.eventBus.emits?.length ? ` emits: ${data.eventBus.emits.join(', ')}` : ''}${data.eventBus.listens?.length ? ` · listens: ${data.eventBus.listens.join(', ')}` : ''}`,
                  ]
                : []),
              ...(data.backendRoutes?.routes?.length
                ? [
                    `- **Backend Routes (${data.backendRoutes.framework || 'http'}):** ${data.backendRoutes.routes
                      .slice(0, 12)
                      .join(', ')}`,
                  ]
                : []),
              ...(data.interfaceWiring
                ? [
                    ...(data.interfaceWiring.implementsContracts?.length
                      ? [
                          `- **Implements:** ${data.interfaceWiring.implementsContracts
                            .map((c) => `${c.symbol || c.name} (\`${c.filePath}\`)`)
                            .join(', ')}`,
                        ]
                      : []),
                    ...(data.interfaceWiring.implementedBy?.length
                      ? [
                          `- **Implemented By (Lollipop):** ${data.interfaceWiring.implementedBy
                            .map((c) => `\`${c.filePath}\``)
                            .join(', ')}`,
                        ]
                      : []),
                    ...(data.interfaceWiring.requiredBy?.length
                      ? [
                          `- **Required By (Socket):** ${data.interfaceWiring.requiredBy
                            .map((c) => `\`${c.filePath}\``)
                            .join(', ')}`,
                        ]
                      : []),
                  ]
                : []),
              ...(data.testCoverage
                ? [
                    `- **Test Coverage:** ${data.testCoverage.directTests} direct · ${data.testCoverage.transitiveTests} transitive · ${data.testCoverage.prodInDegree} prod caller(s)${
                      data.testCoverage.isHighFanInUntested
                        ? ' **[UNTESTED HIGH-CALLER HUB]**'
                        : ''
                    }${
                      data.testCoverage.testNames?.length
                        ? ` (${data.testCoverage.testNames.join(', ')})`
                        : ''
                    }`,
                  ]
                : []),
              '',
              `## Incoming Callers (${incoming.length})`,
              ...(incoming.length
                ? incoming.map((x) => `- \`${x.filePath}\` (\`${x.clusterId}\`)${x.isCycle ? ' **[CYCLE]**' : ''}`)
                : ['- None']),
              '',
              `## Outgoing Dependencies (${outgoing.length})`,
              ...(outgoing.length
                ? outgoing.map((x) => `- \`${x.filePath}\` (\`${x.clusterId}\`)${x.isLazy ? ' *(lazy)*' : ''}${x.isCycle ? ' **[CYCLE]**' : ''}`)
                : ['- None']),
              '',
              `## Diagnostics (${ds.errors.length} ERR · ${ds.anomalies.length} GRAPH · ${ds.lints.length} LINT)`,
              ...ds.errors.map((d) => `- **ERR** L${d.line} \`[${d.rule}]\` ${d.message}`),
              ...ds.anomalies.map((d) => `- **GRAPH** L${d.line} \`[${d.rule}]\` ${d.message}`),
              ...ds.lints.map((d) => `- **LINT** L${d.line} \`[${d.rule}]\` ${d.message}`),
              ...(ds.errors.length + ds.anomalies.length + ds.lints.length === 0 ? ['- Clean (0 diagnostics).'] : []),
            ];
            if (data.ast.steps.length > 0) {
              lines.push('', `## AST Trace — \`${data.ast.functionName}\``);
              for (const s of data.ast.steps) {
                lines.push(`- L${s.codeLines[0]} **${s.label}** ${s.detail} (${s.status})`);
              }
            }
            if (data.contractTs) {
              lines.push('', '## Contract Summary', '```ts', data.contractTs.trim(), '```');
            }
            if (args.include_source && data.sourceCode) {
              lines.push('', '## Source Snippet', '```', data.sourceCode, '```');
            }
            return lines.join('\n');
          },
          'Retry with include_source=false to shrink output.'
        );
      }

      case 'codespace_get_blast_radius': {
        if (args.scope === 'macro') {
          const res = resolveClusterTarget(snapshot, args.target);
          if (res.error) return toolErr(res.error);
          const origin = res.cluster;
          const nodeIds = bp.clusters.map((c) => c.id);
          const blast = computeBlastRadius(
            origin.id,
            nodeIds,
            bp.macroEdges ?? [],
            'dependency'
          );
          const fmtCluster = (id) => {
            const c = snapshot.clusterById.get(id);
            return { id, name: c?.name ?? id };
          };
          const data = {
            scope: 'macro',
            edgeSemantics: 'dependency',
            origin: fmtCluster(origin.id),
            impactedPercent: blast.impactedPercent,
            hop1: blast.hop1Ids.map(fmtCluster),
            hop2: blast.hop2Ids.map(fmtCluster),
            upstream: blast.upstreamIds.map(fmtCluster),
          };
          return formatPayload(data, format, () => [
            `# Macro Blast Radius — \`${origin.id}\` (${data.impactedPercent}% callers impacted)`,
            `- **Direct Callers — Breaks If Edited (${data.hop1.length}):** ${data.hop1.map((x) => `\`${x.id}\``).join(', ') || 'none'}`,
            `- **Transitive Callers (${data.hop2.length}):** ${data.hop2.map((x) => `\`${x.id}\``).join(', ') || 'none'}`,
            `- **Dependencies — What This Relies On (${data.upstream.length}):** ${data.upstream.map((x) => `\`${x.id}\``).join(', ') || 'none'}`,
          ].join('\n'));
        }

        const res = resolveModuleTarget(snapshot, args.target);
        if (res.error) return toolErr(res.error);
        const origin = res.node;
        const scopedNodes = args.cluster_only
          ? bp.mesoNodes.filter((n) => n.clusterId === origin.clusterId)
          : bp.mesoNodes;
        const scopedEdges = args.cluster_only
          ? snapshot.fileEdges.filter(
              (e) => e.sourceClusterId === origin.clusterId && e.targetClusterId === origin.clusterId
            )
          : snapshot.fileEdges;

        const blast = computeBlastRadius(
          origin.id,
          scopedNodes.map((n) => n.id),
          scopedEdges,
          'dependency'
        );
        const fmtMod = (id) => {
          const n = snapshot.mesoById.get(id);
          return {
            id,
            name: n?.name ?? id,
            filePath: toPosix(n?.filePath ?? ''),
            clusterId: n?.clusterId ?? '',
          };
        };
        const data = {
          scope: 'meso',
          edgeSemantics: 'dependency',
          clusterOnly: Boolean(args.cluster_only),
          origin: fmtMod(origin.id),
          impactedPercent: blast.impactedPercent,
          hop1: blast.hop1Ids.map(fmtMod),
          hop2: blast.hop2Ids.map(fmtMod),
          upstream: blast.upstreamIds.map(fmtMod),
        };
        return formatPayload(
          data,
          format,
          () => [
            `# Meso Blast Radius — \`${data.origin.filePath}\` (${data.impactedPercent}% callers impacted${data.clusterOnly ? ', cluster-only' : ', repo-wide'})`,
            `- **Direct Callers — Breaks If Edited (${data.hop1.length}):** ${data.hop1.slice(0, 30).map((x) => `\`${x.filePath}\``).join(', ') || 'none'}`,
            `- **Transitive Callers (${data.hop2.length}):** ${data.hop2.slice(0, 30).map((x) => `\`${x.filePath}\``).join(', ') || 'none'}`,
            `- **Dependencies — What This Relies On (${data.upstream.length}):** ${data.upstream.slice(0, 40).map((x) => `\`${x.filePath}\``).join(', ') || 'none'}`,
          ].join('\n'),
          'Pass cluster_only=true to limit results to the origin module’s cluster.'
        );
      }

      case 'codespace_get_coupling_and_boundaries': {
        const topK = parseIntClamped(args.top_k, 15, 1, 50);

        if (args.scope === 'meso') {
          if (!args.cluster_id) {
            return toolErr(
              `Missing required \`cluster_id\` for scope="meso". Valid cluster IDs include: ${bp.clusters
                .slice(0, 10)
                .map((c) => c.id)
                .join(', ')}.`
            );
          }
          if (!snapshot.clusterById.has(args.cluster_id)) {
            return toolErr(
              `Unknown cluster_id "${args.cluster_id}". Valid cluster IDs include: ${bp.clusters
                .slice(0, 10)
                .map((c) => c.id)
                .join(', ')}.`
            );
          }
        }

        const compliance = evaluateBoundaryCompliance({
          zoomLevel: args.scope === 'macro' ? 1 : 2,
          clusters: bp.clusters,
          macroEdges: bp.macroEdges ?? [],
          mesoNodes: bp.mesoNodes,
          mesoEdges: bp.mesoEdges ?? [],
          activeClusterId: args.cluster_id ?? '',
          projectName: bp.project,
        });

        let couplingItems;
        if (args.scope === 'macro') {
          const degMap = computeConcurrencyMap(
            bp.clusters.map((c) => c.id),
            bp.macroEdges ?? [],
            new Set(),
            true
          );
          couplingItems = bp.clusters
            .map((c) => {
              const m = degMap.get(c.id) ?? { inDegree: 0, outDegree: 0, role: 'normal' };
              const tierInfo = classifyMacroTierWithReason(c);
              return {
                id: c.id,
                name: c.name,
                tier: tierInfo.tier,
                tierReason: tierInfo.reason,
                inDegree: m.inDegree,
                outDegree: m.outDegree,
                role: m.role,
              };
            })
            .sort((a, b) => b.inDegree + b.outDegree - (a.inDegree + a.outDegree))
            .slice(0, topK);
        } else {
          const cNodes = bp.mesoNodes.filter((n) => n.clusterId === args.cluster_id);
          const degMap = computeConcurrencyMap(
            cNodes.map((n) => n.id),
            snapshot.fileEdges.filter(
              (e) => e.sourceClusterId === args.cluster_id && e.targetClusterId === args.cluster_id
            ),
            new Set(),
            true
          );
          couplingItems = cNodes
            .map((n) => {
              const m = degMap.get(n.id) ?? { inDegree: 0, outDegree: 0, role: 'normal' };
              const tierInfo = classifyMesoTierWithReason(n);
              return {
                id: n.id,
                name: n.name,
                filePath: toPosix(n.filePath),
                tier: tierInfo.tier,
                tierReason: tierInfo.reason,
                inDegree: m.inDegree,
                outDegree: m.outDegree,
                role: m.role,
              };
            })
            .sort((a, b) => b.inDegree + b.outDegree - (a.inDegree + a.outDegree))
            .slice(0, topK);
        }

        const data = {
          scope: args.scope,
          ...(args.scope === 'meso' ? { clusterId: args.cluster_id } : {}),
          topCoupled: couplingItems,
          boundaryCompliance: {
            score: compliance.score,
            totalCheckedEdges: compliance.totalCheckedEdges,
            violations: compliance.violations.map((v) => ({
              rule: v.rule,
              severity: v.severity,
              title: v.title,
              failureExplanation: v.failureExplanation,
              sourceId: v.sourceId,
              targetId: v.targetId,
            })),
          },
        };

        return formatPayload(data, format, () => {
          const lines = [
            `# Coupling & Boundaries — ${args.scope === 'macro' ? bp.project : `\`${args.cluster_id}\``}`,
            `- **Boundary Compliance:** ${data.boundaryCompliance.score}% across ${data.boundaryCompliance.totalCheckedEdges} edge(s) (${data.boundaryCompliance.violations.length} violation(s))`,
            '',
            '## Highest Coupling',
            '| Target | Tier | In | Out | Role |',
            '| :--- | :--- | ---: | ---: | :--- |',
            ...couplingItems.map(
              (item) =>
                `| \`${item.filePath || item.id}\` | ${item.tier} | ${item.inDegree} | ${item.outDegree} | ${item.role} |`
            ),
            '',
            '## Boundary Violations',
            ...(data.boundaryCompliance.violations.length
              ? data.boundaryCompliance.violations.map(
                  (v) => `- **${v.severity.toUpperCase()}** \`[${v.rule}]\` ${v.title} — ${v.failureExplanation}`
                )
              : ['- None detected.']),
          ];
          return lines.join('\n');
        });
      }

      case 'codespace_get_diagnostics': {
        const limit = parseIntClamped(args.limit, 40, 1, 100);
        const offset = parseIntClamped(args.offset, 0, 0, 100_000);
        const ruleFilter = String(args.rule || '').trim().toLowerCase();

        if (args.cluster_id && !snapshot.clusterById.has(args.cluster_id)) {
          return toolErr(
            `Unknown cluster_id "${args.cluster_id}". Valid cluster IDs include: ${bp.clusters
              .slice(0, 10)
              .map((c) => c.id)
              .join(', ')}.`
          );
        }

        const tierRank = { error: 0, anomaly: 1, lint: 2 };
        const counts = { error: 0, anomaly: 0, lint: 0 };
        const all = [];

        for (const n of bp.mesoNodes) {
          if (args.cluster_id && n.clusterId !== args.cluster_id) continue;
          for (const d of n.lintDiagnostics ?? []) {
            const tier = getDiagnosticTier(d);
            counts[tier] += 1;
            if (args.tier && tier !== args.tier) continue;
            if (ruleFilter && !String(d.rule || '').toLowerCase().includes(ruleFilter)) continue;
            all.push({
              filePath: toPosix(n.filePath),
              line: d.line,
              tier,
              rule: d.rule,
              message: d.message,
              moduleId: n.id,
              clusterId: n.clusterId,
            });
          }
        }

        all.sort(
          (a, b) =>
            tierRank[a.tier] - tierRank[b.tier] ||
            a.filePath.localeCompare(b.filePath) ||
            a.line - b.line
        );

        const page = all.slice(offset, offset + limit);
        const hasMore = offset + page.length < all.length;

        const includeCycles = !args.tier || args.tier === 'anomaly';
        const cycleEdges = includeCycles
          ? snapshot.fileEdges
              .filter((e) => {
                if (!e.isCycle) return false;
                if (
                  args.cluster_id &&
                  e.sourceClusterId !== args.cluster_id &&
                  e.targetClusterId !== args.cluster_id
                ) {
                  return false;
                }
                return true;
              })
              .slice(0, 40)
              .map((e) => ({
                source: toPosix(snapshot.mesoById.get(e.source)?.filePath ?? e.source),
                target: toPosix(snapshot.mesoById.get(e.target)?.filePath ?? e.target),
              }))
          : [];

        const data = {
          counts,
          total: all.length,
          count: page.length,
          offset,
          has_more: hasMore,
          next_offset: hasMore ? offset + page.length : null,
          diagnostics: page,
          ...(includeCycles ? { cycleEdges } : {}),
        };

        return formatPayload(
          data,
          format,
          () => {
            const lines = [
              `# Diagnostics (${counts.error} ERR · ${counts.anomaly} GRAPH · ${counts.lint} LINT)`,
              `Showing ${page.length} of ${all.length} matching item(s) (offset=${offset}${hasMore ? `, next_offset=${data.next_offset}` : ''}):`,
              ...page.map(
                (d) => `- **${d.tier.toUpperCase()}** \`${d.filePath}:${d.line}\` \`[${d.rule}]\` ${d.message}`
              ),
            ];
            if (includeCycles && cycleEdges.length > 0) {
              lines.push('', `## Cycle Edges (${cycleEdges.length})`);
              for (const ce of cycleEdges) {
                lines.push(`- \`${ce.source}\` → \`${ce.target}\``);
              }
            }
            if (hasMore) {
              lines.push('', `Pass \`offset=${data.next_offset}\` to inspect the next page.`);
            }
            return lines.join('\n');
          },
          'Pass tier="error", tier="anomaly", cluster_id, or smaller limit.'
        );
      }

      case 'codespace_get_overlay': {
        const overlay = loadOverlayWithStaleness(snapshot.dir, bp);
        const includeStale = args.include_stale !== false;
        let resolvedTargetId = null;
        if (args.target) {
          const cMatch = resolveClusterTarget(snapshot, args.target);
          const mMatch = resolveModuleTarget(snapshot, args.target);
          if (args.target_kind === 'cluster' && cMatch.cluster) resolvedTargetId = cMatch.cluster.id;
          else if (args.target_kind === 'module' && mMatch.node) resolvedTargetId = mMatch.node.id;
          else resolvedTargetId = mMatch.node?.id ?? cMatch.cluster?.id ?? String(args.target).trim();
        }
        const items = overlay.annotations.filter((a) => {
          if (!includeStale && a.stale) return false;
          if (args.target_kind && a.targetKind !== args.target_kind) return false;
          if (args.category && a.category !== args.category) return false;
          if (resolvedTargetId && a.targetId !== resolvedTargetId) return false;
          return true;
        });
        const staleCount = overlay.annotations.filter((a) => a.stale).length;
        const data = {
          storagePath: overlay.storagePath,
          total: overlay.annotations.length,
          staleCount,
          count: items.length,
          annotations: items,
        };
        return formatPayload(data, format, () => {
          if (items.length === 0) {
            return `# AI Semantic Overlay\n- **Total notes:** ${overlay.annotations.length} (${staleCount} stale)\n- **Storage:** \`${overlay.storagePath}\`\n\nNo matching annotations.`;
          }
          const lines = [
            `# AI Semantic Overlay (${items.length} shown · ${overlay.annotations.length} total · ${staleCount} stale)`,
            `- **Storage:** \`${overlay.storagePath}\``,
            '',
          ];
          for (const a of items) {
            lines.push(
              `## [${a.category.toUpperCase()}${a.stale ? ' · STALE' : ''}] ${a.title}`,
              `- **Target:** \`${a.targetKind}:${a.filePath || a.targetId}\` · **Author:** ${a.author}${a.patternName ? ` · **Pattern:** ${a.patternName}` : ''}${a.riskLevel ? ` · **Risk:** ${a.riskLevel}` : ''}`,
              ...(a.staleReason ? [`- **Stale Reason:** ${a.staleReason}`] : []),
              a.summary,
              ...(a.invariants?.length ? a.invariants.map((inv) => `- Invariant: ${inv}`) : []),
              ''
            );
          }
          return lines.join('\n').trim();
        });
      }

      case 'codespace_upsert_overlay_note': {
        const targetKind = String(args.target_kind || '');
        let targetId = String(args.target || '').trim();
        let filePath;
        if (targetKind === 'cluster') {
          const { cluster, error: cErr } = resolveClusterTarget(snapshot, args.target);
          if (cErr) return toolErr(cErr);
          targetId = cluster.id;
        } else if (targetKind === 'module') {
          const { node, error: mErr } = resolveModuleTarget(snapshot, args.target);
          if (mErr) return toolErr(mErr);
          targetId = node.id;
          filePath = toPosix(node.filePath);
        } else if (targetKind !== 'edge') {
          return toolErr(`Invalid target_kind "${targetKind}". Expected cluster, module, or edge.`);
        }

        const { annotation, overlay } = upsertOverlayAnnotation(
          snapshot.dir,
          {
            targetKind,
            targetId,
            filePath,
            category: args.category,
            title: args.title,
            summary: args.summary,
            invariants: args.invariants,
            patternName: args.pattern_name,
            riskLevel: args.risk_level,
            author: args.author,
          },
          bp
        );

        const data = {
          storagePath: overlay.storagePath,
          total: overlay.annotations.length,
          annotation,
        };
        return formatPayload(data, format, () =>
          [
            `# Saved AI Overlay Note`,
            `- **ID:** \`${annotation.id}\``,
            `- **Target:** \`${annotation.targetKind}:${annotation.filePath || annotation.targetId}\``,
            `- **Category:** \`${annotation.category}\` · **Author:** ${annotation.author}`,
            ...(annotation.contentHash ? [`- **Content Hash:** \`${annotation.contentHash}\``] : []),
            `- **Storage:** \`${overlay.storagePath}\` (${overlay.annotations.length} total note(s))`,
            '',
            `> ${annotation.title}: ${annotation.summary}`,
          ].join('\n')
        );
      }

      case 'codespace_clear_overlay': {
        let targetId = args.target ? String(args.target).trim() : undefined;
        if (targetId) {
          const mMatch = resolveModuleTarget(snapshot, targetId);
          const cMatch = resolveClusterTarget(snapshot, targetId);
          targetId = mMatch.node?.id ?? cMatch.cluster?.id ?? targetId;
        }
        if (!args.note_id && !targetId && !args.stale_only && !args.clear_all) {
          return toolErr('Provide at least one selector: note_id, target, stale_only, or clear_all.');
        }
        const { removedCount, overlay } = clearOverlayAnnotations(
          snapshot.dir,
          {
            noteId: args.note_id,
            targetId,
            category: args.category,
            staleOnly: Boolean(args.stale_only),
            clearAll: Boolean(args.clear_all),
          },
          bp
        );
        const data = {
          removedCount,
          remaining: overlay.annotations.length,
          storagePath: overlay.storagePath,
        };
        return formatPayload(
          data,
          format,
          () =>
            `Cleared **${removedCount}** AI overlay note(s). Remaining: **${overlay.annotations.length}** (\`${overlay.storagePath}\`).`
        );
      }

      case 'codespace_check_diff_health': {
        const report = evaluateDiffHealth(bp);
        return formatPayload(report, format, () => {
          const lines = [
            `# Diff Health Gate — ${report.status.toUpperCase()}`,
            '',
            `${report.summary}`,
            `- **Scope:** \`${report.scope}\` (${report.baseLabel})`,
            `- **Metrics:** block=${report.metrics.blockCount} · warn=${report.metrics.warnCount} · errors=${report.metrics.errorsInScope} · cycles=${report.metrics.cyclesInScope} · boundaryLeaks=${report.metrics.boundaryViolationsInScope} · untestedHubs=${report.metrics.untestedHubsInScope} · godModules=${report.metrics.godModulesInScope}`,
          ];
          if (report.findings.length > 0) {
            lines.push('', '## Findings');
            for (const f of report.findings.slice(0, 40)) {
              lines.push(`- **[${f.severity.toUpperCase()}]** \`${f.rule}\` on \`${f.target}\` — ${f.message}`);
              lines.push(`  - *Fix:* ${f.fixHint}`);
            }
          }
          return lines.join('\n');
        });
      }

      case 'codespace_propose_ghost_diff': {
        const sim = simulateGhostProposal(bp, args);
        if (sim.error) return toolErr(sim.error);
        const { proposal, store } = upsertGhostProposal(snapshot.dir, {
          proposalId: args.proposal_id,
          proposal: sim.proposal,
          verdict: sim.verdict,
        });
        const v = sim.verdict;
        const data = {
          proposal,
          verdict: v,
          storagePath: store.storagePath,
          totalProposals: store.proposals.length,
        };
        return formatPayload(data, format, () => {
          const lines = [
            `# Ghost Diff Proposal \`${proposal.id}\` — ${v.verdict.toUpperCase()}`,
            '',
            `- **Title:** ${proposal.title} (\`${proposal.clusterId}\`)`,
            `- **Headline:** ${v.headline}`,
            `- **Before → After:** Compliance **${v.complianceBefore}% → ${v.complianceAfter}%** · L1 Cluster Cycles **${v.clusterCyclesBefore} → ${v.clusterCyclesAfter}** · L2 Cycles **${v.mesoCyclesBefore} → ${v.mesoCyclesAfter}** · Back-Edges **${v.backEdgesBefore} → ${v.backEdgesAfter}**`,
            `- **Diff:** +${proposal.addNodes.length} node(s), +${proposal.addEdges.length} edge(s), -${proposal.removeEdges.length} edge(s)`,
            `- **Blast:** ${v.blastSummary.touchedExistingCount} existing touched · max ${v.blastSummary.maxDirectCallers} direct caller(s) · ${v.blastSummary.untestedTouchedCount} untested hub(s)`,
          ];
          if (v.newViolations.length > 0) {
            lines.push('', '## New Violations (Fix Before Editing!)');
            for (const x of v.newViolations) lines.push(`- ${x}`);
          }
          if (v.resolvedViolations.length > 0) {
            lines.push('', '## Resolved Violations');
            for (const x of v.resolvedViolations) lines.push(`- ${x}`);
          }
          if (v.newMesoCycles.length > 0 || v.newClusterCycles.length > 0) {
            lines.push('', '## New Cycles Introduced');
            if (v.newClusterCycles.length > 0) lines.push(`- L1 Clusters: ${v.newClusterCycles.join(', ')}`);
            if (v.newMesoCycles.length > 0) lines.push(`- L2 Modules: ${v.newMesoCycles.join(', ')}`);
          }
          lines.push('', `> **Guidance:** ${v.guidance}`);
          lines.push(`> Stored in \`${store.storagePath}\` (status: \`pending\` — live in Companion Bridge 3D view).`);
          return lines.join('\n');
        });
      }

      case 'codespace_get_ghost_diffs': {
        const store = loadGhostDiffs(snapshot.dir);
        let proposals = store.proposals;
        if (args.proposal_id) {
          proposals = proposals.filter((p) => p.id === String(args.proposal_id));
        }
        if (args.status) {
          proposals = proposals.filter((p) => p.status === String(args.status));
        }
        const data = {
          storagePath: store.storagePath,
          total: proposals.length,
          proposals,
        };
        return formatPayload(data, format, () => {
          if (proposals.length === 0) {
            return `No Ghost Diff proposals found (\`${store.storagePath}\`).`;
          }
          const lines = [`# Live MCP Ghost Diffs (${proposals.length})`, ''];
          for (const p of proposals) {
            lines.push(
              `- **\`${p.id}\`** [${p.status.toUpperCase()}] — **${p.title}** (\`${p.clusterId}\`) · verdict: \`${p.verdict?.verdict || 'unknown'}\``
            );
            if (p.humanDecisionNote) {
              lines.push(`  - *Human note:* ${p.humanDecisionNote}`);
            }
          }
          return lines.join('\n');
        });
      }

      case 'codespace_clear_ghost_diff': {
        if (!args.proposal_id && !args.clear_all) {
          return toolErr('Provide either proposal_id or clear_all=true.');
        }
        const { removed, store } = clearGhostProposals(snapshot.dir, {
          proposalId: args.proposal_id ? String(args.proposal_id) : undefined,
          clearAll: Boolean(args.clear_all),
        });
        const data = {
          removedCount: removed,
          remaining: store.proposals.length,
          storagePath: store.storagePath,
        };
        return formatPayload(
          data,
          format,
          () =>
            `Cleared **${removed}** Ghost Diff proposal(s). Remaining: **${store.proposals.length}** (\`${store.storagePath}\`).`
        );
      }

      default:
        return toolErr(`Unhandled tool "${name}".`);
    }
  }

  function handleMessage(msg) {
    if (!msg || typeof msg !== 'object' || msg.jsonrpc !== '2.0') {
      return {
        jsonrpc: '2.0',
        id: msg?.id ?? null,
        error: { code: -32600, message: 'Invalid JSON-RPC 2.0 request.' },
      };
    }

    const hasId = Object.prototype.hasOwnProperty.call(msg, 'id') && msg.id !== undefined;
    const method = msg.method;

    // Notifications produce no response
    if (!hasId) {
      return null;
    }

    if (method === 'initialize') {
      const clientProto = msg.params?.protocolVersion;
      const protocolVersion = SUPPORTED_PROTOCOLS.has(clientProto)
        ? clientProto
        : DEFAULT_PROTOCOL;
      return {
        jsonrpc: '2.0',
        id: msg.id,
        result: {
          protocolVersion,
          capabilities: {
            tools: { listChanged: false },
          },
          serverInfo: {
            name: SERVER_NAME,
            version: SERVER_VERSION,
          },
        },
      };
    }

    if (method === 'ping') {
      return { jsonrpc: '2.0', id: msg.id, result: {} };
    }

    if (method === 'tools/list') {
      return {
        jsonrpc: '2.0',
        id: msg.id,
        result: { tools: TOOL_DEFINITIONS },
      };
    }

    if (method === 'tools/call') {
      const toolName = msg.params?.name;
      const toolArgs = msg.params?.arguments;
      if (typeof toolName !== 'string' || !toolName) {
        return {
          jsonrpc: '2.0',
          id: msg.id,
          error: { code: -32602, message: 'tools/call requires a string params.name.' },
        };
      }
      try {
        const result = callTool(toolName, toolArgs);
        return { jsonrpc: '2.0', id: msg.id, result };
      } catch (err) {
        const text = err instanceof Error ? err.message : String(err);
        process.stderr.write(`[codespace-mcp] tool error (${toolName}): ${text}\n`);
        return {
          jsonrpc: '2.0',
          id: msg.id,
          result: toolErr(`Tool "${toolName}" failed: ${text}`),
        };
      }
    }

    return {
      jsonrpc: '2.0',
      id: msg.id,
      error: { code: -32601, message: `Method not found: ${String(method)}` },
    };
  }

  return { handleMessage, callTool, rootDir, allowAnyDir, defaultHostTools, tools: TOOL_DEFINITIONS };
}

function startStdioServer() {
  const config = parseCliArgs(process.argv.slice(2));
  const handler = createMcpHandler(config);
  process.stderr.write(
    `[codespace-mcp] ready (root=${config.rootDir}, allowAnyDir=${config.allowAnyDir}, hostTools=${config.hostTools})\n`
  );

  const rl = readline.createInterface({
    input: process.stdin,
    crlfDelay: Infinity,
  });

  rl.on('line', (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let parsed;
    try {
      parsed = JSON.parse(trimmed);
    } catch {
      process.stdout.write(
        `${JSON.stringify({
          jsonrpc: '2.0',
          id: null,
          error: { code: -32700, message: 'Parse error: invalid JSON.' },
        })}\n`
      );
      return;
    }

    const resp = handler.handleMessage(parsed);
    if (resp !== null) {
      process.stdout.write(`${JSON.stringify(resp)}\n`);
    }
  });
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
  startStdioServer();
}
