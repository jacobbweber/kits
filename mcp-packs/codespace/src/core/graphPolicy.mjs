/**
 * Shared pure Core / Policy graph analysis engine.
 * Single deterministic source of truth used by BOTH the browser UI (via TS wrappers)
 * and Node.js tooling (CodeSpace MCP server & tests). Zero external dependencies.
 */

/**
 * Compute blast radius from originId.
 * - `dependency` (default for real repos & MCP): edges point Importer -> Imported.
 *   Editing `origin` breaks its CALLERS (`backward`: hop1 = direct callers, hop2 = transitive callers),
 *   while `upstreamIds` holds what `origin` DEPENDS ON (`forward`, <= 2 hops).
 * - `dataflow` (`NEXUS-CORE` simulated pipeline): edges represent runtime message flow.
 *   `hop1`/`hop2` traverse `forward` downstream impact; `upstreamIds` traverses `backward`.
 *
 * @param {string} originId
 * @param {string[]} nodeIds
 * @param {Array<{ source: string, target: string }>} edges
 * @param {'dependency' | 'dataflow'} [edgeSemantics='dependency']
 */
export function computeBlastRadius(
  originId,
  nodeIds,
  edges,
  edgeSemantics = 'dependency'
) {
  const forward = new Map();
  const backward = new Map();

  for (const id of nodeIds) {
    forward.set(id, []);
    backward.set(id, []);
  }

  for (const edge of edges) {
    if (forward.has(edge.source)) {
      forward.get(edge.source).push(edge.target);
    }
    if (backward.has(edge.target)) {
      backward.get(edge.target).push(edge.source);
    }
  }

  const roles = {};
  for (const id of nodeIds) {
    roles[id] = 'unaffected';
  }
  if (!nodeIds.includes(originId)) {
    return {
      originId,
      roles,
      hop1Ids: [],
      hop2Ids: [],
      upstreamIds: [],
      impactedPercent: 0,
      edgeSemantics,
    };
  }

  roles[originId] = 'origin';

  const nodeIdSet = new Set(nodeIds);
  const impactAdj = edgeSemantics === 'dataflow' ? forward : backward;
  const secondaryAdj = edgeSemantics === 'dataflow' ? backward : forward;

  const hop1Set = new Set();
  const hop2Set = new Set();
  const queue = [{ id: originId, dist: 0 }];
  const visited = new Set([originId]);

  while (queue.length > 0) {
    const current = queue.shift();
    for (const next of impactAdj.get(current.id) ?? []) {
      if (!nodeIdSet.has(next) || visited.has(next)) continue;
      visited.add(next);
      const nextDist = current.dist + 1;
      if (nextDist === 1) {
        hop1Set.add(next);
        roles[next] = 'hop1';
      } else {
        hop2Set.add(next);
        roles[next] = 'hop2';
      }
      queue.push({ id: next, dist: nextDist });
    }
  }

  const upstreamSet = new Set();
  const upQueue = [{ id: originId, dist: 0 }];
  const upVisited = new Set([originId]);

  while (upQueue.length > 0) {
    const current = upQueue.shift();
    if (current.dist >= 2) continue;
    for (const adj of secondaryAdj.get(current.id) ?? []) {
      if (!nodeIdSet.has(adj) || upVisited.has(adj)) continue;
      upVisited.add(adj);
      if (roles[adj] === 'unaffected') {
        upstreamSet.add(adj);
        roles[adj] = 'upstream';
      }
      upQueue.push({ id: adj, dist: current.dist + 1 });
    }
  }

  const impactedCount = 1 + hop1Set.size + hop2Set.size;
  const impactedPercent = Math.round(
    (impactedCount / Math.max(1, nodeIds.length)) * 100
  );

  return {
    originId,
    roles,
    hop1Ids: Array.from(hop1Set),
    hop2Ids: Array.from(hop2Set),
    upstreamIds: Array.from(upstreamSet),
    impactedPercent,
    edgeSemantics,
  };
}

/**
 * Compute static fan-in / fan-out degree & coupling role (plus demo queue depth).
 * @param {string[]} nodeIds
 * @param {Array<{ source: string, target: string }>} edges
 * @param {Set<string>} [bottleneckIds]
 * @param {boolean} [fixed]
 */
export function computeConcurrencyMap(
  nodeIds,
  edges,
  bottleneckIds = new Set(),
  fixed = false
) {
  const inMap = new Map();
  const outMap = new Map();

  for (const id of nodeIds) {
    inMap.set(id, 0);
    outMap.set(id, 0);
  }

  for (const edge of edges) {
    if (outMap.has(edge.source)) {
      outMap.set(edge.source, outMap.get(edge.source) + 1);
    }
    if (inMap.has(edge.target)) {
      inMap.set(edge.target, inMap.get(edge.target) + 1);
    }
  }

  const result = new Map();
  for (const id of nodeIds) {
    const inDegree = inMap.get(id) ?? 0;
    const outDegree = outMap.get(id) ?? 0;
    const isBottleneck = bottleneckIds.has(id);

    let role = 'normal';
    if (isBottleneck && !fixed) {
      role = 'bottleneck';
    } else if (inDegree >= 2 && outDegree >= 2) {
      role = 'hub';
    } else if (outDegree >= 2) {
      role = 'fan_out';
    } else if (inDegree >= 2) {
      role = 'fan_in';
    }

    const queuePct = isBottleneck
      ? fixed
        ? 14
        : 84
      : Math.min(62, inDegree * 18 + (outDegree >= 2 ? 12 : 6));

    let couplingProfile = 'balanced';
    if (isBottleneck && !fixed) {
      couplingProfile = 'bottleneck';
    } else if (inDegree >= 3 && outDegree <= 1) {
      couplingProfile = 'stable_foundation';
    } else if ((inDegree >= 3 && outDegree >= 3) || (inDegree >= 2 && outDegree >= 2 && inDegree + outDegree >= 6)) {
      couplingProfile = 'coupled_hub';
    } else if (outDegree >= 4 && inDegree <= 2) {
      couplingProfile = 'orchestrator';
    }

    result.set(id, {
      inDegree,
      outDegree,
      role,
      couplingProfile,
      queuePct,
    });
  }

  return result;
}

const ADAPTER_NAME_HINTS = [
  'LEDGER',
  'SINK',
  'AUDIT',
  'HUD',
  'SCENE',
  'GATEWAY',
  'ADAPTER',
  'SHIM',
  'CLIENT',
  'CONTROLLER',
  'STORAGE',
  'LOG',
];

const ADAPTER_PATH_HINTS = [
  '/private/',
  '/adapters/',
  '/controllers/',
  '/components/hud/',
  '/components/scene/',
];

const ADAPTER_MACRO_IDS = new Set([
  'private',
  'adapters',
  'controllers',
  'tests',
  'components-hud',
  'components-scene',
  'orchestration-ledgers',
  'auth-gateway',
]);

const ADAPTER_MACRO_SUFFIXES = [
  '-adapter',
  '-coordinator',
  '-cli',
  '-tests',
  '-capture',
  '-validation',
];

export function classifyMesoTierWithReason(node) {
  const pathLower = (node.filePath || '').replace(/\\/g, '/').toLowerCase();
  const isMockOrTestPath = /(?:^|\/)(?:__tests__|tests?|mocks?|fixtures?|stubs?)\//i.test(pathLower);
  if (node.kind === 'contract' && !isMockOrTestPath) {
    return {
      tier: 'contract',
      reason: 'Contract role defining shared interfaces, types, or schemas.',
    };
  }
  const isExplicitCorePath = /(?:^|\/)(?:core|policy|domain)\//i.test(pathLower);
  const feRoles = node.frontendSeam?.roles ?? [];
  const ioList = Array.isArray(node.externalIo) ? node.externalIo : [];
  if (isExplicitCorePath && node.kind === 'logic_core' && (node.dbSeam || ioList.length > 0)) {
    const seams = Array.from(new Set([...ioList, ...(node.dbSeam ? ['db'] : [])])).join(', ');
    return {
      tier: 'core',
      reason: `Inside Core/Policy folder but touches external I/O (${seams}) — boundary leak candidate.`,
    };
  }
  if (feRoles.some((r) => r === 'route' || r === 'page' || r === 'api_client')) {
    return {
      tier: 'adapter',
      reason: 'Touches web UI route or HTTP client boundary.',
    };
  }
  if (node.dbSeam) {
    return {
      tier: 'adapter',
      reason: 'Directly owns database schema, migration, or query logic.',
    };
  }
  if (ioList.length > 0) {
    return {
      tier: 'adapter',
      reason: `Touches external I/O boundary (${ioList.join(', ')}) — not pure domain policy.`,
    };
  }
  const matchedPath = ADAPTER_PATH_HINTS.find(
    (h) => pathLower.includes(h) || pathLower.startsWith(h.slice(1))
  );
  if (matchedPath) {
    return {
      tier: 'adapter',
      reason: `Path is inside outer UI/I/O/Adapter folder (${matchedPath.replace(/^\/|\/$/g, '')}).`,
    };
  }
  if (node.kind === 'agent_worker') {
    return {
      tier: 'adapter',
      reason: 'Coordinator role orchestrating workflows, state, or external I/O.',
    };
  }
  const upper = String(node.name || '').toUpperCase();
  const matchedHint = ADAPTER_NAME_HINTS.find((h) => upper.includes(h));
  if (matchedHint) {
    return {
      tier: 'adapter',
      reason: `Filename indicates boundary or I/O adapter (${matchedHint}).`,
    };
  }
  if (node.kind === 'contract') {
    return {
      tier: 'contract',
      reason: 'Contract role defining shared interfaces, types, or schemas.',
    };
  }
  return {
    tier: 'core',
    reason: 'Pure domain logic or data model (Core / Policy).',
  };
}

export function classifyMesoTier(node) {
  return classifyMesoTierWithReason(node).tier;
}

export function classifyMacroTierWithReason(cluster) {
  const idLower = String(cluster.id || '').toLowerCase();
  if (
    cluster.kind === 'contract' ||
    idLower.includes('contract') ||
    idLower.includes('type') ||
    idLower.includes('schema')
  ) {
    return {
      tier: 'contract',
      reason: 'Shared contracts, types, or schemas cluster.',
    };
  }
  if (
    cluster.kind === 'agent_worker' ||
    ADAPTER_MACRO_IDS.has(idLower) ||
    ADAPTER_MACRO_SUFFIXES.some((s) => idLower.endsWith(s))
  ) {
    return {
      tier: 'adapter',
      reason: 'Outer UI, I/O, CLI, test, or coordinator layer.',
    };
  }
  return {
    tier: 'core',
    reason: 'Core domain logic or data cluster.',
  };
}

export function classifyMacroTier(cluster) {
  return classifyMacroTierWithReason(cluster).tier;
}

export function evaluateBoundaryCompliance({
  zoomLevel,
  clusters,
  macroEdges,
  mesoNodes,
  mesoEdges,
  activeClusterId,
  projectName,
}) {
  const tiers = {};
  const tierReasons = {};
  const violations = [];
  const isDemoProject = projectName === 'NEXUS-CORE';

  if (zoomLevel === 1) {
    for (const c of clusters) {
      const classified = classifyMacroTierWithReason(c);
      tiers[c.id] = classified.tier;
      tierReasons[c.id] = classified.reason;
    }

    const clusterIds = clusters.map((c) => c.id);
    const sccResult = findDirectedCycleSets(clusterIds, macroEdges);
    const emittedCyclePairs = new Set();

    for (const edge of macroEdges) {
      const src = clusters.find((c) => c.id === edge.source);
      const dst = clusters.find((c) => c.id === edge.target);
      if (!src || !dst) continue;

      if (isDemoProject) {
        if (edge.id === 'me-payments-ledgers') {
          violations.push({
            id: `viol-${edge.id}`,
            edgeId: edge.id,
            sourceId: edge.source,
            targetId: edge.target,
            rule: 'arch/bypass-contract-hub',
            severity: 'error',
            title: `${src.name} → ${dst.name}`,
            failureExplanation:
              'Writes directly to immutable ledgers bypassing Risk Eval / Contract verification.',
            fixLabel: 'Route via Gate',
          });
        }
        continue;
      }

      if (sccResult.cycleEdgeIds.has(edge.id || `${edge.source}->${edge.target}`)) {
        const pairKey = [edge.source, edge.target].sort().join('<->');
        if (!emittedCyclePairs.has(pairKey)) {
          emittedCyclePairs.add(pairKey);
          violations.push({
            id: `viol-cycle-${pairKey}`,
            edgeId: edge.id,
            sourceId: edge.source,
            targetId: edge.target,
            rule: 'arch/cluster-cycle',
            severity: 'warning',
            title: `${src.name} ↔ ${dst.name}`,
            failureExplanation:
              'Mutual dependency cycle between subsystems — changes ripple in both directions, turning two folders into one hidden monolith.',
            fixLabel: 'Extract Contract',
          });
        }
      } else if (edge.source === 'components-hud' && edge.target === 'data') {
        violations.push({
          id: `viol-${edge.id}`,
          edgeId: edge.id,
          sourceId: edge.source,
          targetId: edge.target,
          rule: 'arch/ui-bypasses-store',
          severity: 'warning',
          title: `${src.name} → ${dst.name}`,
          failureExplanation:
            'UI HUD layer imports data definitions directly instead of going through State Store.',
          fixLabel: 'Route via Gate',
        });
      } else if (tiers[src.id] === 'core' && tiers[dst.id] === 'adapter') {
        violations.push({
          id: `viol-${edge.id}`,
          edgeId: edge.id,
          sourceId: edge.source,
          targetId: edge.target,
          rule: 'arch/core-imports-adapter',
          severity: 'warning',
          title: `${src.name} → ${dst.name}`,
          failureExplanation:
            'Core cluster imports an outer Adapter/UI/I/O cluster directly. Depend on a stable Contract instead so UI/I/O changes do not ripple into core logic.',
          fixLabel: 'Route via Gate',
        });
      }
    }

    const total = macroEdges.length;
    const score = Math.max(
      0,
      Math.round(((total - violations.length) / Math.max(1, total)) * 100)
    );
    return { score, totalCheckedEdges: total, violations, tiers, tierReasons };
  }

  // Level 2 / Level 3 Meso compliance evaluation
  const clusterNodes = mesoNodes.filter((n) => n.clusterId === activeClusterId);
  const clusterEdges = mesoEdges.filter(
    (e) => e.clusterId === activeClusterId && !e.isGhost
  );

  for (const n of clusterNodes) {
    const classified = classifyMesoTierWithReason(n);
    tiers[n.id] = classified.tier;
    tierReasons[n.id] = classified.reason;
  }

  for (const edge of clusterEdges) {
    const src = clusterNodes.find((n) => n.id === edge.source);
    const dst = clusterNodes.find((n) => n.id === edge.target);
    if (!src || !dst) continue;

    const srcTier = tiers[src.id];
    const dstTier = tiers[dst.id];

    if (isDemoProject) {
      if (edge.id === 'pe-tx-ledger') {
        violations.push({
          id: `viol-${edge.id}`,
          edgeId: edge.id,
          sourceId: edge.source,
          targetId: edge.target,
          rule: 'arch/no-direct-ledger-write',
          severity: 'error',
          title: `${src.name} → ${dst.name}`,
          failureExplanation:
            'Raw Data Model writes straight to external Ledger Adapter without passing a Contract Gate.',
          fixLabel: 'Insert Contract Gate',
        });
      } else if (edge.id === 'pe-risk-ledger') {
        violations.push({
          id: `viol-${edge.id}`,
          edgeId: edge.id,
          sourceId: edge.source,
          targetId: edge.target,
          rule: 'arch/core-to-adapter-direct',
          severity: 'error',
          title: `${src.name} → ${dst.name}`,
          failureExplanation:
            'Logic Core commits directly to Ledger storage adapter — a schema change breaks both sides together.',
          fixLabel: 'Insert Contract Gate',
        });
      } else if (
        srcTier === 'core' &&
        dstTier === 'adapter' &&
        src.kind === 'data_model' &&
        !edge.id.startsWith('fix-')
      ) {
        violations.push({
          id: `viol-${edge.id}`,
          edgeId: edge.id,
          sourceId: edge.source,
          targetId: edge.target,
          rule: 'arch/model-to-adapter',
          severity: 'warning',
          title: `${src.name} → ${dst.name}`,
          failureExplanation:
            'Core Data Model couples directly to an outer Adapter without an intervening Contract Gate.',
          fixLabel: 'Insert Contract Gate',
        });
      }
      continue;
    }

    if (
      srcTier === 'core' &&
      dstTier === 'adapter' &&
      !edge.id.startsWith('fix-')
    ) {
      violations.push({
        id: `viol-${edge.id}`,
        edgeId: edge.id,
        sourceId: edge.source,
        targetId: edge.target,
        rule: 'arch/core-imports-adapter',
        severity: 'warning',
        title: `${src.name} → ${dst.name}`,
        failureExplanation:
          'Core module depends directly on an outer Adapter module without a Contract boundary in between.',
        fixLabel: 'Insert Contract Gate',
      });
    }
  }

  const total = clusterEdges.length;
  const score = Math.max(
    0,
    Math.round(((total - violations.length) / Math.max(1, total)) * 100)
  );
  return { score, totalCheckedEdges: total, violations, tiers, tierReasons };
}

export function getDiagnosticTier(diag) {
  if (diag.severity === 'error') return 'error';
  if (diag.category === 'anomaly' || String(diag.rule || '').startsWith('graph/')) {
    return 'anomaly';
  }
  return 'lint';
}

export function summarizeDiagnostics(diags) {
  const errors = [];
  const anomalies = [];
  const lints = [];
  for (const d of diags) {
    const tier = getDiagnosticTier(d);
    if (tier === 'error') errors.push(d);
    else if (tier === 'anomaly') anomalies.push(d);
    else lints.push(d);
  }
  return { errors, anomalies, lints };
}

export function getClusterDiagnosticCounts(clusterId, mesoNodes) {
  let errorCount = 0;
  let anomalyCount = 0;
  let lintCount = 0;
  for (const node of mesoNodes) {
    if (node.clusterId !== clusterId) continue;
    const summary = summarizeDiagnostics(node.lintDiagnostics);
    errorCount += summary.errors.length;
    anomalyCount += summary.anomalies.length;
    lintCount += summary.lints.length;
  }
  return { errorCount, anomalyCount, lintCount };
}

/**
 * Compute a focused Flow / Slice subgraph around originId so massive clusters
 * show only the collaborating callers (reverse BFS) and dependencies (forward BFS).
 *
 * @param {string} originId
 * @param {string[]} nodeIds
 * @param {Array<{ id?: string, source: string, target: string }>} edges
 * @param {{ maxCallerDepth?: number, maxDepDepth?: number, maxNodes?: number }} [options]
 */
export function computeFlowSlice(originId, nodeIds, edges, options = {}) {
  const maxCallerDepth = options.maxCallerDepth ?? 3;
  const maxDepDepth = options.maxDepDepth ?? 3;
  const maxNodes = Math.max(1, options.maxNodes ?? 36);

  const roles = {};
  const depths = {};
  for (const id of nodeIds) {
    roles[id] = 'excluded';
  }
  const totalCount = nodeIds.length;
  if (!originId || !nodeIds.includes(originId)) {
    return {
      originId: originId || '',
      roles,
      depths,
      callerIds: [],
      dependencyIds: [],
      bothIds: [],
      participatingIds: [],
      sliceEdgeIds: [],
      hiddenCount: totalCount,
      totalCount,
    };
  }

  const nodeIdSet = new Set(nodeIds);
  const forward = new Map();
  const backward = new Map();
  for (const id of nodeIds) {
    forward.set(id, []);
    backward.set(id, []);
  }
  for (const edge of edges) {
    if (!nodeIdSet.has(edge.source) || !nodeIdSet.has(edge.target)) continue;
    if (edge.source === edge.target) continue;
    forward.get(edge.source).push(edge.target);
    backward.get(edge.target).push(edge.source);
  }

  const bfsDepths = (adj, maxDepth) => {
    const map = new Map();
    const queue = [{ id: originId, d: 0 }];
    map.set(originId, 0);
    while (queue.length > 0) {
      const cur = queue.shift();
      if (cur.d >= maxDepth) continue;
      for (const next of adj.get(cur.id) ?? []) {
        if (map.has(next)) continue;
        map.set(next, cur.d + 1);
        queue.push({ id: next, d: cur.d + 1 });
      }
    }
    map.delete(originId);
    return map;
  };

  const callerDepthMap = bfsDepths(backward, maxCallerDepth);
  const depDepthMap = bfsDepths(forward, maxDepDepth);

  const allCallers = Array.from(callerDepthMap.entries()).sort(
    (a, b) => a[1] - b[1] || a[0].localeCompare(b[0])
  );
  const allDeps = Array.from(depDepthMap.entries()).sort(
    (a, b) => a[1] - b[1] || a[0].localeCompare(b[0])
  );

  // Build ordered candidates prioritizing cycle ('both') nodes, then alternating closest callers & deps
  const participatingSet = new Set([originId]);
  const bothCandidates = allCallers
    .filter(([id]) => depDepthMap.has(id))
    .sort((a, b) => Math.min(a[1], depDepthMap.get(a[0])) - Math.min(b[1], depDepthMap.get(b[0])));
  for (const [id] of bothCandidates) {
    if (participatingSet.size >= maxNodes) break;
    participatingSet.add(id);
  }

  const pureCallers = allCallers.filter(([id]) => !depDepthMap.has(id));
  const pureDeps = allDeps.filter(([id]) => !callerDepthMap.has(id));
  let ci = 0;
  let di = 0;
  while (participatingSet.size < maxNodes && (ci < pureCallers.length || di < pureDeps.length)) {
    if (ci < pureCallers.length) {
      participatingSet.add(pureCallers[ci++][0]);
    }
    if (participatingSet.size < maxNodes && di < pureDeps.length) {
      participatingSet.add(pureDeps[di++][0]);
    }
  }

  roles[originId] = 'origin';
  depths[originId] = 0;

  const callerIds = [];
  const dependencyIds = [];
  const bothIds = [];
  for (const id of participatingSet) {
    if (id === originId) continue;
    const isCaller = callerDepthMap.has(id);
    const isDep = depDepthMap.has(id);
    if (isCaller && isDep) {
      roles[id] = 'both';
      depths[id] = Math.min(callerDepthMap.get(id), depDepthMap.get(id));
      bothIds.push(id);
    } else if (isCaller) {
      roles[id] = 'caller';
      depths[id] = callerDepthMap.get(id);
      callerIds.push(id);
    } else if (isDep) {
      roles[id] = 'dependency';
      depths[id] = depDepthMap.get(id);
      dependencyIds.push(id);
    }
  }

  callerIds.sort((a, b) => (depths[a] ?? 9) - (depths[b] ?? 9) || a.localeCompare(b));
  dependencyIds.sort((a, b) => (depths[a] ?? 9) - (depths[b] ?? 9) || a.localeCompare(b));
  bothIds.sort((a, b) => (depths[a] ?? 9) - (depths[b] ?? 9) || a.localeCompare(b));

  const sliceEdgeIds = [];
  for (const edge of edges) {
    if (participatingSet.has(edge.source) && participatingSet.has(edge.target)) {
      sliceEdgeIds.push(edge.id || `${edge.source}->${edge.target}`);
    }
  }

  const participatingIds = Array.from(participatingSet);
  return {
    originId,
    roles,
    depths,
    callerIds,
    dependencyIds,
    bothIds,
    participatingIds,
    sliceEdgeIds,
    hiddenCount: Math.max(0, totalCount - participatingIds.length),
    totalCount,
  };
}

function formatSubDomainLabel(key) {
  return String(key || 'core')
    .replace(/[-_]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function extractStemPrefix(fileName) {
  const stem = String(fileName || '').replace(/\.[^.]+$/, '');
  const delimParts = stem.split(/[-_.]/).filter(Boolean);
  if (delimParts.length >= 2 && delimParts[0].length >= 3) {
    return delimParts[0].toLowerCase();
  }
  const camelMatch = stem.match(/^([A-Z][a-z]{2,}|[a-z]{3,})/);
  if (camelMatch) return camelMatch[1].toLowerCase();
  return 'core';
}

function tokenizeStem(fileName) {
  const stem = String(fileName || '').replace(/\.[^.]+$/, '');
  const parts = stem.split(/[-_.]/).filter(Boolean).map((t) => t.toLowerCase());
  if (parts.length >= 2) return parts;
  const camelMatch = stem.match(/^([A-Z][a-z]{2,}|[a-z]{3,})/);
  return camelMatch ? [camelMatch[1].toLowerCase()] : ['core'];
}

function findSharedPrefixLength(tokenLists) {
  if (tokenLists.length < 2) return 0;
  let peel = 0;
  for (let idx = 0; idx < 2; idx++) {
    const counts = new Map();
    for (const tokens of tokenLists) {
      if (tokens.length <= idx + 1) continue;
      const tok = tokens[idx];
      counts.set(tok, (counts.get(tok) ?? 0) + 1);
    }
    let bestCount = 0;
    let bestTok = '';
    for (const [tok, count] of counts.entries()) {
      if (count > bestCount) {
        bestCount = count;
        bestTok = tok;
      }
    }
    if (!bestTok || bestCount / tokenLists.length < 0.7) break;
    // Verify most entries match this exact prefix token at position idx
    peel = idx + 1;
    // Filter downstream tokenLists mentally by checking exact prefix chain in next loop
    tokenLists = tokenLists.filter((t) => t.length > idx + 1 && t[idx] === bestTok);
    if (tokenLists.length < 2) break;
  }
  return peel;
}

/**
 * Group mega-clusters (> threshold files) into meaningful capability sub-domains
 * so Level 2 shows 8–16 clickable pedestals instead of a 120-file grid wall.
 */
export function buildClusterSubDomains(clusterNodes, clusterEdges, options = {}) {
  const threshold = options.threshold ?? 60;
  const maxGroups = Math.max(4, options.maxGroups ?? 16);

  if (!Array.isArray(clusterNodes) || clusterNodes.length <= threshold) {
    return {
      isSubDomained: false,
      groups: [],
      edges: [],
      groupByNodeId: {},
    };
  }

  const dirPartsByNode = clusterNodes.map((n) => {
    const posix = String(n.filePath || n.name || '').replace(/\\/g, '/');
    const parts = posix.split('/').filter(Boolean);
    const fileName = parts.pop() || n.name || '';
    return { node: n, dirs: parts, fileName };
  });

  // Compute longest common directory prefix
  let commonLen = 0;
  if (dirPartsByNode.length > 0) {
    const firstDirs = dirPartsByNode[0].dirs;
    for (let i = 0; i < firstDirs.length; i++) {
      const seg = firstDirs[i];
      if (dirPartsByNode.every((item) => item.dirs[i] === seg)) {
        commonLen++;
      } else {
        break;
      }
    }
  }

  const withoutSubDirCount = dirPartsByNode.filter((item) => item.dirs.length <= commonLen).length;
  const useStemFallback = withoutSubDirCount / Math.max(1, dirPartsByNode.length) >= 0.65;

  let sharedStemPrefix = 0;
  let tokenLists = null;
  if (useStemFallback) {
    tokenLists = dirPartsByNode.map((item) => tokenizeStem(item.fileName));
    sharedStemPrefix = findSharedPrefixLength(tokenLists);
  }

  const buckets = new Map();
  dirPartsByNode.forEach((item, idx) => {
    let rawKey = 'core';
    if (useStemFallback && tokenLists) {
      const tokens = tokenLists[idx];
      const targetIdx =
        sharedStemPrefix > 0 && tokens.length > sharedStemPrefix ? sharedStemPrefix : 0;
      rawKey = tokens[targetIdx] || tokens[0] || extractStemPrefix(item.fileName);
    } else {
      rawKey = item.dirs.length > commonLen ? item.dirs[commonLen].toLowerCase() : 'core';
    }
    const key = rawKey.replace(/[^a-z0-9_-]/gi, '') || 'core';
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(item.node);
  });

  const sortedBuckets = Array.from(buckets.entries()).sort(
    (a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])
  );

  let kept = sortedBuckets;
  let tailNodes = [];
  if (sortedBuckets.length > maxGroups) {
    kept = sortedBuckets.filter(([, arr], idx) => idx < maxGroups - 1 && arr.length >= 2);
    if (kept.length === 0) kept = sortedBuckets.slice(0, maxGroups - 1);
    const keptSet = new Set(kept.map(([k]) => k));
    tailNodes = sortedBuckets.filter(([k]) => !keptSet.has(k)).flatMap(([, arr]) => arr);
  }

  const finalBuckets = [...kept];
  if (tailNodes.length > 0) {
    finalBuckets.push(['other', tailNodes]);
  }

  // Single-bucket degeneration guard: drop straight to the 36-node paged canvas
  if (finalBuckets.length < 2) {
    return {
      isSubDomained: false,
      groups: [],
      edges: [],
      groupByNodeId: {},
    };
  }

  const cols = Math.min(5, Math.max(1, Math.ceil(Math.sqrt(finalBuckets.length))));
  const rows = Math.ceil(finalBuckets.length / cols);
  const spaceX = 4.4;
  const spaceZ = 3.35;

  const groupByNodeId = {};
  const groups = finalBuckets.map(([key, nodes], idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    let errorCount = 0;
    let anomalyCount = 0;
    let lintCount = 0;
    const kindCounts = new Map();
    for (const n of nodes) {
      groupByNodeId[n.id] = key;
      const sum = summarizeDiagnostics(n.lintDiagnostics || []);
      errorCount += sum.errors.length;
      anomalyCount += sum.anomalies.length;
      lintCount += sum.lints.length;
      const k = n.kind || 'logic_core';
      kindCounts.set(k, (kindCounts.get(k) ?? 0) + 1);
    }
    const dominantKind =
      Array.from(kindCounts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'logic_core';

    return {
      id: key,
      label: formatSubDomainLabel(key),
      nodeIds: nodes.map((n) => n.id),
      moduleCount: nodes.length,
      errorCount,
      anomalyCount,
      lintCount,
      dominantKind,
      position: [
        Number(((col - (cols - 1) / 2) * spaceX).toFixed(2)),
        0,
        Number(((row - (rows - 1) / 2) * spaceZ).toFixed(2)),
      ],
    };
  });

  const edgeAgg = new Map();
  for (const edge of clusterEdges || []) {
    const sg = groupByNodeId[edge.source];
    const tg = groupByNodeId[edge.target];
    if (!sg || !tg || sg === tg) continue;
    const key = `${sg}->${tg}`;
    if (!edgeAgg.has(key)) {
      edgeAgg.set(key, {
        id: `sube-${edgeAgg.size}`,
        source: sg,
        target: tg,
        weight: 0,
      });
    }
    edgeAgg.get(key).weight += 1;
  }

  return {
    isSubDomained: true,
    groups,
    edges: Array.from(edgeAgg.values()),
    groupByNodeId,
  };
}

function getNodeAttentionRank(node, includeLint = false) {
  const sum = summarizeDiagnostics(node?.lintDiagnostics || []);
  const isError = node?.status === 'failing' || sum.errors.length > 0;
  const errCount = Math.max(sum.errors.length, node?.status === 'failing' ? 1 : 0);
  const anomCount = sum.anomalies.length;
  const lintCount = sum.lints.length;
  let tier = 0;
  if (isError) tier = 3;
  else if (anomCount > 0) tier = 2;
  else if (includeLint && lintCount > 0) tier = 1;
  return { tier, errCount, anomCount, lintCount, isError };
}

/**
 * Select high-signal modules (ERR -> GRAPH -> optional LINT) to pin visibly
 * in front of condensed sub-domain/prefix pedestals so issues are never hidden.
 */
export function selectAttentionNodes(nodes, options = {}) {
  const includeLint = Boolean(options.includeLint);
  const maxItems = Math.max(1, options.maxItems ?? 8);
  const list = Array.isArray(nodes) ? nodes : [];

  let errorNodeCount = 0;
  let anomalyNodeCount = 0;
  let lintNodeCount = 0;
  const flagged = [];

  for (const node of list) {
    const rank = getNodeAttentionRank(node, includeLint);
    if (rank.isError) errorNodeCount += 1;
    else if (rank.anomCount > 0) anomalyNodeCount += 1;
    else if (rank.lintCount > 0) lintNodeCount += 1;
    if (rank.tier > 0) {
      flagged.push({ node, rank });
    }
  }

  flagged.sort(
    (a, b) =>
      b.rank.tier - a.rank.tier ||
      b.rank.errCount - a.rank.errCount ||
      b.rank.anomCount - a.rank.anomCount ||
      b.rank.lintCount - a.rank.lintCount ||
      String(a.node.name || '').localeCompare(String(b.node.name || ''))
  );

  return {
    items: flagged.slice(0, maxItems).map((f) => f.node),
    totalAttentionCount: flagged.length,
    errorNodeCount,
    anomalyNodeCount,
    lintNodeCount,
  };
}

/**
 * Hard-cap Level 2 leaf rendering to compact pages (default 36 modules)
 * with Signal (ERR -> GRAPH -> LINT -> degree) or A-Z sorting and off-page warning counts.
 */
export function paginateMesoNodes(nodes, edges, options = {}) {
  const pageSize = Math.max(1, options.pageSize ?? 36);
  const sortMode = options.sortMode === 'alpha' ? 'alpha' : 'signal';
  const includeLintInAttention = Boolean(options.includeLintInAttention);
  const list = Array.isArray(nodes) ? nodes : [];

  const degree = new Map();
  for (const e of edges || []) {
    if (!e?.source || !e?.target) continue;
    degree.set(e.source, (degree.get(e.source) ?? 0) + 1);
    degree.set(e.target, (degree.get(e.target) ?? 0) + 1);
  }

  const sorted = [...list].sort((a, b) => {
    if (sortMode === 'alpha') {
      return String(a.name || '').localeCompare(String(b.name || ''));
    }
    const ra = getNodeAttentionRank(a, true);
    const rb = getNodeAttentionRank(b, true);
    if (ra.tier !== rb.tier) return rb.tier - ra.tier;
    if (ra.errCount !== rb.errCount) return rb.errCount - ra.errCount;
    if (ra.anomCount !== rb.anomCount) return rb.anomCount - ra.anomCount;
    const degDiff = (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0);
    if (degDiff !== 0) return degDiff;
    return String(a.name || '').localeCompare(String(b.name || ''));
  });

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePageIndex = Math.max(0, Math.min(Number(options.pageIndex) || 0, totalPages - 1));
  const pageNodes = sorted.slice(safePageIndex * pageSize, (safePageIndex + 1) * pageSize);
  const visibleIds = new Set(pageNodes.map((n) => n.id));

  let hiddenAttentionCount = 0;
  for (const node of sorted) {
    if (visibleIds.has(node.id)) continue;
    const rank = getNodeAttentionRank(node, includeLintInAttention);
    if (rank.tier > 0) hiddenAttentionCount += 1;
  }

  return {
    pageNodes,
    pageIndex: safePageIndex,
    totalPages,
    totalCount: sorted.length,
    pageSize,
    hiddenAttentionCount,
  };
}

function tokenizeClusterName(cluster) {
  const raw = String(cluster?.name || cluster?.id || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
  return raw ? raw.split(/\s+/).filter(Boolean) : ['other'];
}

function formatFamilyLabel(key) {
  if (key === 'other') return 'OTHER';
  return String(key || 'OTHER')
    .replace(/[-_]+/g, ' ')
    .toUpperCase();
}

/**
 * Group mega-repo Level 1 clusters (> 32 hubs) into readable Family Pedestals
 * with shared leading-prefix peeling (e.g. bevy_ecs_* -> ECS, openhuman-agent* -> AGENT).
 */
export function buildMacroFamilies(clusters, macroEdges, mesoNodes, options = {}) {
  const threshold = Math.max(8, options.threshold ?? 32);
  const maxFamilies = Math.max(4, options.maxFamilies ?? 18);
  const list = Array.isArray(clusters) ? clusters : [];

  if (list.length <= threshold) {
    return {
      isGrouped: false,
      families: [],
      edges: [],
      familyByClusterId: {},
      peeledPrefix: null,
    };
  }

  const diagByCluster = new Map();
  for (const node of mesoNodes || []) {
    const cid = node?.clusterId;
    if (!cid) continue;
    let d = diagByCluster.get(cid);
    if (!d) {
      d = { errorCount: 0, anomalyCount: 0, lintCount: 0 };
      diagByCluster.set(cid, d);
    }
    const sum = summarizeDiagnostics(node.lintDiagnostics || []);
    d.errorCount += sum.errors.length;
    d.anomalyCount += sum.anomalies.length;
    d.lintCount += sum.lints.length;
  }

  const tokensByCluster = new Map();
  const leadCounts = new Map();
  for (const c of list) {
    const toks = tokenizeClusterName(c);
    tokensByCluster.set(c.id, toks);
    const lead = toks[0];
    if (lead && lead.length >= 2) {
      leadCounts.set(lead, (leadCounts.get(lead) ?? 0) + 1);
    }
  }

  let peeledPrefix = null;
  const topLead = Array.from(leadCounts.entries()).sort((a, b) => b[1] - a[1])[0];
  if (topLead && topLead[1] / list.length >= 0.35) {
    peeledPrefix = topLead[0];
  }

  const buckets = new Map();
  for (const c of list) {
    const toks = tokensByCluster.get(c.id) || ['other'];
    let key = toks[0] || 'other';
    if (peeledPrefix && toks[0] === peeledPrefix) {
      key = toks[1] || peeledPrefix;
    }
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(c);
  }

  const scoreBucket = (arr) => {
    let errorCount = 0;
    let anomalyCount = 0;
    let moduleCount = 0;
    for (const c of arr) {
      const d = diagByCluster.get(c.id);
      if (d) {
        errorCount += d.errorCount;
        anomalyCount += d.anomalyCount;
      }
      moduleCount += Number(c.moduleCount ?? 0);
    }
    return { errorCount, anomalyCount, clusterCount: arr.length, moduleCount };
  };

  const sortedBuckets = Array.from(buckets.entries()).sort((a, b) => {
    const sa = scoreBucket(a[1]);
    const sb = scoreBucket(b[1]);
    return (
      (sb.errorCount > 0 ? 1 : 0) - (sa.errorCount > 0 ? 1 : 0) ||
      (sb.anomalyCount > 0 ? 1 : 0) - (sa.anomalyCount > 0 ? 1 : 0) ||
      sb.clusterCount - sa.clusterCount ||
      sb.moduleCount - sa.moduleCount ||
      a[0].localeCompare(b[0])
    );
  });

  let kept = sortedBuckets;
  let tailClusters = [];
  if (sortedBuckets.length > maxFamilies) {
    kept = sortedBuckets.slice(0, maxFamilies - 1);
    tailClusters = sortedBuckets.slice(maxFamilies - 1).flatMap(([, arr]) => arr);
  }

  const finalBuckets = [...kept];
  if (tailClusters.length > 0) {
    finalBuckets.push(['other', tailClusters]);
  }

  if (finalBuckets.length < 2) {
    return {
      isGrouped: false,
      families: [],
      edges: [],
      familyByClusterId: {},
      peeledPrefix: null,
    };
  }

  const cols = Math.min(5, Math.max(2, Math.ceil(Math.sqrt(finalBuckets.length))));
  const rows = Math.ceil(finalBuckets.length / cols);
  const spaceX = 5.4;
  const spaceZ = 4.2;

  const familyByClusterId = {};
  const families = finalBuckets.map(([key, arr], idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    let moduleCount = 0;
    let errorCount = 0;
    let anomalyCount = 0;
    let lintCount = 0;
    const kindCounts = new Map();
    const archCounts = new Map();

    for (const c of arr) {
      familyByClusterId[c.id] = key;
      moduleCount += Number(c.moduleCount ?? 0);
      const d = diagByCluster.get(c.id);
      if (d) {
        errorCount += d.errorCount;
        anomalyCount += d.anomalyCount;
        lintCount += d.lintCount;
      }
      const k = c.kind || 'logic_core';
      kindCounts.set(k, (kindCounts.get(k) ?? 0) + 1);
      const a = c.visualArchetype || 'payments_deck';
      archCounts.set(a, (archCounts.get(a) ?? 0) + 1);
    }

    const dominantKind =
      Array.from(kindCounts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'logic_core';
    const visualArchetype =
      Array.from(archCounts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'payments_deck';

    return {
      id: key,
      label: formatFamilyLabel(key),
      clusterIds: arr.map((c) => c.id),
      clusterCount: arr.length,
      moduleCount,
      errorCount,
      anomalyCount,
      lintCount,
      kind: dominantKind,
      visualArchetype,
      position: [
        Number(((col - (cols - 1) / 2) * spaceX).toFixed(2)),
        0,
        Number(((row - (rows - 1) / 2) * spaceZ).toFixed(2)),
      ],
    };
  });

  const edgeAgg = new Map();
  for (const e of macroEdges || []) {
    const sf = familyByClusterId[e.source];
    const tf = familyByClusterId[e.target];
    if (!sf || !tf || sf === tf) continue;
    const key = `${sf}->${tf}`;
    if (!edgeAgg.has(key)) {
      edgeAgg.set(key, {
        id: `fame-${edgeAgg.size}`,
        source: sf,
        target: tf,
        count: 0,
        isBridge: false,
        isEvent: false,
      });
    }
    const entry = edgeAgg.get(key);
    entry.count += 1;
    if (e.isBridge) entry.isBridge = true;
    if (e.isEvent) entry.isEvent = true;
  }

  const edges = Array.from(edgeAgg.values())
    .sort((a, b) => b.count - a.count)
    .slice(0, 36);

  return {
    isGrouped: true,
    families,
    edges,
    familyByClusterId,
    peeledPrefix,
  };
}

/**
 * Place a drilled macro family subset cleanly on a compact orbital layout (capped at 32 hubs)
 * so members never overlap or clip off-screen.
 */
export function layoutMacroSubset(subsetClusters, maxItems = 32) {
  const list = Array.isArray(subsetClusters) ? subsetClusters : [];
  const sorted = [...list]
    .sort((a, b) => Number(b.moduleCount ?? 0) - Number(a.moduleCount ?? 0))
    .slice(0, maxItems);

  if (sorted.length === 0) return [];
  if (sorted.length === 1) {
    return [{ ...sorted[0], position: [0, 0, 0] }];
  }

  const innerCount = Math.min(sorted.length - 1, 10);
  const innerRx = 6.2;
  const innerRz = 4.6;
  const outerRx = 11.4;
  const outerRz = 8.4;

  return sorted.map((c, idx) => {
    if (idx === 0) return { ...c, position: [0, 0, 0] };
    if (idx <= innerCount) {
      const angle = ((idx - 1) / innerCount) * Math.PI * 2 - Math.PI * 0.5;
      return {
        ...c,
        position: [
          Number((Math.cos(angle) * innerRx).toFixed(2)),
          0,
          Number((Math.sin(angle) * innerRz).toFixed(2)),
        ],
      };
    }
    const outerIdx = idx - 1 - innerCount;
    const outerTotal = sorted.length - 1 - innerCount;
    const angle = (outerIdx / Math.max(1, outerTotal)) * Math.PI * 2 - Math.PI * 0.5;
    return {
      ...c,
      position: [
        Number((Math.cos(angle) * outerRx).toFixed(2)),
        0,
        Number((Math.sin(angle) * outerRz).toFixed(2)),
      ],
    };
  });
}

/**
 * Iterative Tarjan SCC over a directed graph returning nodes & edges belonging to
 * multi-node strongly connected components (mutual cycles).
 */
export function findDirectedCycleSets(nodeIds, edges) {
  const idSet = new Set(nodeIds);
  const adj = new Map();
  for (const id of nodeIds) adj.set(id, []);
  for (const edge of edges) {
    if (!idSet.has(edge.source) || !idSet.has(edge.target)) continue;
    if (edge.source === edge.target) continue;
    adj.get(edge.source).push(edge.target);
  }

  let index = 0;
  const indices = new Map();
  const lowlink = new Map();
  const onStack = new Set();
  const tarjanStack = [];
  const nodeScc = new Map();
  const cycleNodeIds = new Set();
  let sccCounter = 0;

  for (const start of nodeIds) {
    if (indices.has(start)) continue;
    const callStack = [{ node: start, nextIdx: 0 }];
    indices.set(start, index);
    lowlink.set(start, index);
    index++;
    tarjanStack.push(start);
    onStack.add(start);

    while (callStack.length > 0) {
      const frame = callStack[callStack.length - 1];
      const neighbors = adj.get(frame.node) || [];
      if (frame.nextIdx < neighbors.length) {
        const w = neighbors[frame.nextIdx++];
        if (!indices.has(w)) {
          indices.set(w, index);
          lowlink.set(w, index);
          index++;
          tarjanStack.push(w);
          onStack.add(w);
          callStack.push({ node: w, nextIdx: 0 });
        } else if (onStack.has(w)) {
          lowlink.set(frame.node, Math.min(lowlink.get(frame.node), indices.get(w)));
        }
      } else {
        callStack.pop();
        if (callStack.length > 0) {
          const parent = callStack[callStack.length - 1].node;
          lowlink.set(parent, Math.min(lowlink.get(parent), lowlink.get(frame.node)));
        }
        if (lowlink.get(frame.node) === indices.get(frame.node)) {
          const comp = [];
          while (tarjanStack.length > 0) {
            const w = tarjanStack.pop();
            onStack.delete(w);
            comp.push(w);
            nodeScc.set(w, sccCounter);
            if (w === frame.node) break;
          }
          if (comp.length >= 2) {
            for (const w of comp) cycleNodeIds.add(w);
          }
          sccCounter++;
        }
      }
    }
  }

  const cycleEdgeIds = new Set();
  for (const edge of edges) {
    if (!idSet.has(edge.source) || !idSet.has(edge.target) || edge.source === edge.target) continue;
    if (
      cycleNodeIds.has(edge.source) &&
      cycleNodeIds.has(edge.target) &&
      nodeScc.get(edge.source) === nodeScc.get(edge.target)
    ) {
      cycleEdgeIds.add(edge.id || `${edge.source}->${edge.target}`);
    }
  }

  return { cycleNodeIds, cycleEdgeIds };
}

/**
 * Arrange Level 1 Macro clusters in 3 dependency-flow tiers (left-to-right):
 *   Tier 0: ENTRY & ADAPTERS  ->  Tier 1: DOMAIN / LOGIC  ->  Tier 2: FOUNDATIONS
 * Surfaces cluster cycles (Tarjan SCC) and backward right-to-left edges immediately.
 */
export function layoutMacroFlow(clusters, macroEdges, mesoNodes = []) {
  const list = Array.isArray(clusters) ? clusters : [];
  const edges = Array.isArray(macroEdges) ? macroEdges : [];
  const nodeList = Array.isArray(mesoNodes) ? mesoNodes : [];
  const clusterIds = list.map((c) => c.id);
  const idSet = new Set(clusterIds);

  const inDeg = new Map();
  const outDeg = new Map();
  for (const id of clusterIds) {
    inDeg.set(id, 0);
    outDeg.set(id, 0);
  }
  for (const e of edges) {
    if (!idSet.has(e.source) || !idSet.has(e.target) || e.source === e.target) continue;
    outDeg.set(e.source, (outDeg.get(e.source) ?? 0) + 1);
    inDeg.set(e.target, (inDeg.get(e.target) ?? 0) + 1);
  }

  // Count observed boundary seams per cluster
  const clusterStats = new Map();
  for (const n of nodeList) {
    if (!idSet.has(n.clusterId)) continue;
    const cur = clusterStats.get(n.clusterId) ?? { total: 0, edgeBound: 0, ioCount: 0 };
    cur.total += 1;
    const touchesIo = (n.externalIo?.length ?? 0) > 0 || Boolean(n.dbSeam);
    if (touchesIo) cur.ioCount += 1;
    if (n.frontendSeam || touchesIo) cur.edgeBound += 1;
    clusterStats.set(n.clusterId, cur);
  }

  const { cycleNodeIds, cycleEdgeIds } = findDirectedCycleSets(clusterIds, edges);
  const tierByClusterId = {};
  const tierBuckets = [[], [], []];
  const isolatedClusterIds = [];

  for (const c of list) {
    const ins = inDeg.get(c.id) ?? 0;
    const outs = outDeg.get(c.id) ?? 0;
    if (ins === 0 && outs === 0) isolatedClusterIds.push(c.id);

    const macroTier = classifyMacroTierWithReason(c).tier;
    const stat = clusterStats.get(c.id);
    const mostlyEdgeBound = stat && stat.total >= 2 && stat.edgeBound / stat.total >= 0.6;
    const hasHeavyIo =
      Boolean(stat) &&
      (stat.ioCount >= 3 || (stat.total >= 2 && stat.ioCount / stat.total >= 0.4));
    const isUtilityOrDataName =
      /(?:types?|contracts?|schemas?|models?|data|shared|common|utils?|helpers?|core-types|constants)/i.test(
        c.id
      );
    const isTestCluster = /(?:tests?|specs?|unittests?|benchmark|perftest)/i.test(c.id);

    let tierIndex = 1; // Domain / Logic default
    if (
      macroTier === 'contract' ||
      (c.kind === 'data_model' && outs <= 1 && ins > 0 && !hasHeavyIo) ||
      (!isTestCluster &&
        ins > 0 &&
        outs === 0 &&
        (!hasHeavyIo || isUtilityOrDataName) &&
        Number(c.moduleCount ?? 0) <= 18)
    ) {
      tierIndex = 2; // Foundations
    } else if (
      macroTier === 'adapter' ||
      isTestCluster ||
      (ins === 0 && outs > 0) ||
      (mostlyEdgeBound && ins <= outs)
    ) {
      tierIndex = 0; // Entry & Adapters
    }
    tierByClusterId[c.id] = tierIndex;
    tierBuckets[tierIndex].push(c);
  }

  // Collapse empty outer margin visually if only 1 or 2 tiers are populated
  const tierBaseX = [-13.5, 0, 13.5];
  const positioned = [];
  const laneHeaders = [];
  const tierLabels = [
    { tier: 0, label: 'ENTRY & ADAPTERS →', hint: 'UI, CLI, tests, and I/O entrypoints' },
    { tier: 1, label: 'DOMAIN / LOGIC →', hint: 'Core orchestration and business rules' },
    { tier: 2, label: 'FOUNDATIONS', hint: 'Shared contracts, types, and stable utilities' },
  ];

  for (let t = 0; t < 3; t++) {
    const bucket = [...tierBuckets[t]].sort(
      (a, b) => Number(b.moduleCount ?? 0) - Number(a.moduleCount ?? 0) || String(a.name).localeCompare(String(b.name))
    );
    if (bucket.length === 0) continue;

    const baseX = tierBaseX[t];
    const twoCols = bucket.length > 5;
    const rowCount = twoCols ? Math.ceil(bucket.length / 2) : bucket.length;
    const rowSpacing = rowCount >= 5 ? 5.8 : 6.2;
    const startZ = -((rowCount - 1) * rowSpacing) / 2;

    for (let i = 0; i < bucket.length; i++) {
      const col = twoCols ? i % 2 : 0;
      const row = twoCols ? Math.floor(i / 2) : i;
      const xOffset = twoCols ? (col === 0 ? -3.6 : 3.6) : 0;
      const x = Number((baseX + xOffset).toFixed(2));
      const z = Number((startZ + row * rowSpacing).toFixed(2));
      positioned.push({
        ...bucket[i],
        position: [x, 0, z],
      });
    }

    laneHeaders.push({
      tier: t,
      label: tierLabels[t].label,
      hint: tierLabels[t].hint,
      count: bucket.length,
      position: [baseX, -1.35, Number((startZ + (rowCount - 1) * rowSpacing + 4.1).toFixed(2))],
    });
  }

  const backEdgeIds = new Set();
  let forwardEdgeCount = 0;
  let backwardEdgeCount = 0;
  for (const e of edges) {
    if (!idSet.has(e.source) || !idSet.has(e.target) || e.source === e.target) continue;
    const st = tierByClusterId[e.source];
    const dt = tierByClusterId[e.target];
    const key = e.id || `${e.source}->${e.target}`;
    if (st > dt) {
      backEdgeIds.add(key);
      backwardEdgeCount++;
    } else if (st < dt) {
      forwardEdgeCount++;
    }
  }

  return {
    clusters: positioned,
    tierByClusterId,
    laneHeaders,
    cycleClusterIds: Array.from(cycleNodeIds),
    cycleEdgeIds: Array.from(cycleEdgeIds),
    backEdgeIds: Array.from(backEdgeIds),
    isolatedClusterIds,
    forwardEdgeCount,
    backwardEdgeCount,
  };
}

/**
 * Plain-English, failure-first architectural reading grounded solely in deterministic
 * graph, seam, and L3 internal-symbol cohesion signals (zero AI guesswork).
 */
export function buildArchitecturalReading({
  zoomLevel,
  cluster,
  node,
  inDegree = 0,
  outDegree = 0,
  isInCycle = false,
  microAnatomy = null,
  totalClusterModules = 0,
}) {
  // Level 3: Internal cohesion & structure reading
  if (zoomLevel === 3 && microAnatomy) {
    if (microAnatomy.mode === 'symbol_map') {
      const symNodes = (microAnatomy.nodes ?? []).filter((n) => n.kind === 'symbol');
      const symIds = new Set(symNodes.map((n) => n.id));
      const adj = new Map();
      for (const id of symIds) adj.set(id, []);
      for (const edge of microAnatomy.edges ?? []) {
        if (symIds.has(edge.source) && symIds.has(edge.target) && edge.source !== edge.target) {
          adj.get(edge.source).push(edge.target);
          adj.get(edge.target).push(edge.source);
        }
      }
      const seen = new Set();
      let componentCount = 0;
      for (const id of symIds) {
        if (seen.has(id)) continue;
        componentCount++;
        const q = [id];
        seen.add(id);
        while (q.length > 0) {
          const cur = q.pop();
          for (const next of adj.get(cur) ?? []) {
            if (!seen.has(next)) {
              seen.add(next);
              q.push(next);
            }
          }
        }
      }
      const symbolCount = symNodes.length;
      if (symbolCount >= 8 && componentCount >= 4) {
        return {
          tone: 'watch',
          headline: 'Low Cohesion',
          summary: `Multi-responsibility file: ${symbolCount} symbols split into ${componentCount} disconnected call groups.`,
          actionCue: 'Candidate to split into smaller modules grouped by shared state or responsibility.',
          cohesion: { componentCount, symbolCount, label: `${componentCount} groups` },
        };
      }
      return {
        tone: 'healthy',
        headline: 'Cohesive Module',
        summary: `${symbolCount} internal symbol(s) organized into ${Math.max(1, componentCount)} connected call group(s).`,
        actionCue: 'Functions relate directly inside this file — easier to reason about and change.',
        cohesion: { componentCount: Math.max(1, componentCount), symbolCount, label: `${Math.max(1, componentCount)} group${componentCount === 1 ? '' : 's'}` },
      };
    }

    if (microAnatomy.mode === 'contract_blueprint') {
      const count = (microAnatomy.nodes ?? []).filter((n) => n.kind === 'contract').length;
      return {
        tone: 'healthy',
        headline: 'Contract Boundary',
        summary: `Defines ${count} shared interface/type contract(s) consumed across module boundaries.`,
        actionCue: 'Keep contract edits additive so downstream callers stay compatible.',
      };
    }

    const stepCount = (microAnatomy.nodes ?? []).length;
    const hasErr = (microAnatomy.nodes ?? []).some((n) => n.status === 'error');
    if (hasErr) {
      return {
        tone: 'risk',
        headline: 'Broken Control Flow',
        summary: 'Contains a syntax, parser, or compiler error node in this execution trace.',
        actionCue: 'Fix the crimson error line before trusting downstream behavior.',
      };
    }
    if (stepCount >= 10) {
      return {
        tone: 'watch',
        headline: 'Dense Control Flow',
        summary: `Traces ${stepCount} sequential/branching steps inside a single routine.`,
        actionCue: 'Consider extracting pure helper functions to flatten nesting and simplify tests.',
      };
    }
    return {
      tone: 'healthy',
      headline: 'Focused Control Flow',
      summary: `Shallow execution path with ${stepCount} traced step(s).`,
      actionCue: 'Easy to read top-to-bottom and cover with unit tests.',
    };
  }

  // Level 2: Module health & role reading
  if (zoomLevel === 2 && node) {
    const loc = Number(node.lineCount ?? 0);
    const ioList = Array.isArray(node.externalIo) ? node.externalIo : [];
    const hasIo = ioList.length > 0 || Boolean(node.dbSeam);
    const isGod =
      (node.archSmells ?? []).some(
        (s) => s === 'god_module' || (typeof s === 'object' && s?.kind === 'god_module')
      ) ||
      (inDegree >= 3 && outDegree >= 5 && loc >= 300);

    if (isGod) {
      return {
        tone: 'risk',
        headline: 'Change Bottleneck',
        summary: `${loc > 0 ? `${loc} LOC, ` : ''}${inDegree} caller(s), ${outDegree} dependenc(ies)${hasIo ? `, touches ${ioList.length ? ioList.join(', ') : 'DB'}` : ''}${node.churnHotspot ? `, ${node.churnHotspot.commits90d} commits/90d` : ''}.`,
        actionCue: 'Extract pure policy rules out of I/O orchestration so unrelated features stop colliding here.',
      };
    }
    if (isInCycle) {
      return {
        tone: 'risk',
        headline: 'Circular Coupling',
        summary: `Participates in a mutual dependency cycle (${inDegree} in · ${outDegree} out).`,
        actionCue: 'Break the loop by extracting a shared Contract that both modules depend on one-way.',
      };
    }
    if (node.testCoverage?.isHighFanInUntested) {
      return {
        tone: 'watch',
        headline: 'Untested Foundation Risk',
        summary: `Depended on by ${inDegree} caller(s) with no linked tests detected.`,
        actionCue: 'Add focused tests before editing — regressions here ripple widely.',
      };
    }
    if ((node.kind === 'contract' || !hasIo) && inDegree >= 3 && outDegree <= 2) {
      return {
        tone: 'healthy',
        headline: 'Stable Foundation',
        summary: `Reused by ${inDegree} caller(s) with only ${outDegree} outgoing dependenc(ies)${hasIo ? '' : ' and zero external I/O'}.`,
        actionCue: 'High reuse here is healthy — keep its public exports backward-compatible.',
      };
    }
    if (node.kind === 'logic_core' && hasIo) {
      const seams = [...ioList, ...(node.dbSeam ? ['db'] : [])];
      const uniqueSeams = Array.from(new Set(seams)).join(', ');
      return {
        tone: 'watch',
        headline: 'Impure Domain Logic',
        summary: `Logic module directly touches external boundary (${uniqueSeams}) — not pure compute.`,
        actionCue: 'Pass I/O in through an adapter interface so business rules stay testable offline.',
      };
    }
    if (node.kind === 'logic_core' && !hasIo) {
      return {
        tone: 'healthy',
        headline: 'Pure Domain Logic',
        summary: `Zero external I/O detected (${inDegree} in · ${outDegree} out).`,
        actionCue: 'Safe to unit-test offline without databases, network mocks, or filesystem setup.',
      };
    }
    if (node.kind === 'agent_worker' || hasIo || node.frontendSeam) {
      return {
        tone: 'neutral',
        headline: 'Boundary / Adapter Module',
        summary: `Owns outer orchestration or external I/O (${inDegree} in · ${outDegree} out).`,
        actionCue: 'Keep this layer thin: translate I/O at the edge and delegate rules to pure core modules.',
      };
    }
    return {
      tone: 'neutral',
      headline: 'Low-Coupling Module',
      summary: `Small dependency footprint (${inDegree} in · ${outDegree} out).`,
      actionCue: 'Easy to modify or replace in isolation with low ripple risk.',
    };
  }

  // Level 1: Subsystem reading
  if (cluster) {
    const sharePct =
      totalClusterModules > 0
        ? Math.round((Number(cluster.moduleCount ?? 0) / totalClusterModules) * 100)
        : 0;
    if (isInCycle) {
      return {
        tone: 'risk',
        headline: 'Circular Subsystem Coupling',
        summary: `Mutual imports link ${cluster.name} with another subsystem (${inDegree} in · ${outDegree} out).`,
        actionCue: 'Move shared types/contracts into a foundation cluster so arrows flow one way.',
      };
    }
    if (sharePct >= 60 && totalClusterModules >= 20) {
      return {
        tone: 'watch',
        headline: 'Monolith Gravity',
        summary: `Contains ${sharePct}% of all scanned files (${cluster.moduleCount} / ${totalClusterModules}).`,
        actionCue: 'Watch for unrelated domains piling into one folder — inspect L2 sub-domains.',
      };
    }
    if (inDegree >= 3 && outDegree >= 3) {
      return {
        tone: 'watch',
        headline: 'High-Traffic Subsystem',
        summary: `Sits in the middle of cross-cluster traffic (${inDegree} incoming · ${outDegree} outgoing).`,
        actionCue: 'Changes to exported interfaces here can affect multiple subsystems at once.',
      };
    }
    if (inDegree >= 2 && outDegree === 0) {
      return {
        tone: 'healthy',
        headline: 'Shared Foundation Layer',
        summary: `Depended on by ${inDegree} subsystem(s) with zero outgoing cluster dependencies.`,
        actionCue: 'Clean one-way foundation — keep it small, stable, and free of UI/I/O imports.',
      };
    }
    if (inDegree === 0 && outDegree > 0) {
      return {
        tone: 'neutral',
        headline: 'Entry / Adapter Layer',
        summary: `Depends on ${outDegree} subsystem(s) with no other cluster importing it.`,
        actionCue: 'Good spot for outer UI, CLI, tests, or startup wiring.',
      };
    }
    if (inDegree === 0 && outDegree === 0) {
      return {
        tone: 'neutral',
        headline: 'Standalone Subsystem',
        summary: `Zero cross-cluster static edges (${cluster.moduleCount} file(s)).`,
        actionCue: 'May run as an isolated tool/script, or link dynamically at runtime.',
      };
    }
    return {
      tone: 'healthy',
      headline: 'Balanced Subsystem',
      summary: `${cluster.moduleCount} file(s) with ${inDegree} incoming and ${outDegree} outgoing cluster edge(s).`,
      actionCue: 'Follow the L1 arrows left-to-right to verify dependencies stay acyclic.',
    };
  }

  return {
    tone: 'neutral',
    headline: 'Architecture Summary',
    summary: 'Select a cluster or module to inspect its deterministic health reading.',
    actionCue: '',
  };
}
