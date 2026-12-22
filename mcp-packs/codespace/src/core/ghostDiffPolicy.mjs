/**
 * CodeSpace 2050 — Pure Architectural Pre-Flight & Diff Health Policy (H1.13 / Pass 5B)
 *
 * Single deterministic source of truth used by both MCP tools and tests.
 * Zero Node/fs/DOM imports. Reuses `graphPolicy.mjs` exclusively so Ghost Diff
 * simulation verdicts and Diff Health Gates can never drift from the 3D UI.
 */

import {
  computeBlastRadius,
  evaluateBoundaryCompliance,
  findDirectedCycleSets,
  layoutMacroFlow,
  summarizeDiagnostics,
} from './graphPolicy.mjs';

const VALID_NODE_KINDS = new Set(['data_model', 'contract', 'logic_core', 'agent_worker']);
const VALID_IO_KINDS = new Set(['http', 'db', 'fs', 'process', 'auth']);
const MAX_ADD_NODES = 8;
const MAX_EDGES = 24;

function toPosix(p) {
  return String(p || '').replace(/\\/g, '/').replace(/^\.\//, '');
}

function clampText(val, maxLen) {
  return String(val ?? '').trim().replace(/\r\n/g, '\n').slice(0, maxLen);
}

function slugId(raw) {
  const s = String(raw || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return s || 'ghost-node';
}

function baseName(filePath) {
  const parts = toPosix(filePath).split('/').filter(Boolean);
  return parts.length > 0 ? parts[parts.length - 1] : 'module.ts';
}

/**
 * Evaluate deterministic architectural health of the live diff (or full repo when
 * no git working-tree changes are present).
 *
 * Returns `{ status: 'pass' | 'warn' | 'block', scope, baseLabel, totalChangedFiles, summary, metrics, findings }`.
 */
export function evaluateDiffHealth(blueprint) {
  const clusters = Array.isArray(blueprint?.clusters) ? blueprint.clusters : [];
  const macroEdges = Array.isArray(blueprint?.macroEdges) ? blueprint.macroEdges : [];
  const mesoNodes = Array.isArray(blueprint?.mesoNodes) ? blueprint.mesoNodes : [];
  const mesoEdges = Array.isArray(blueprint?.mesoEdges) ? blueprint.mesoEdges : [];
  const fileEdges = Array.isArray(blueprint?.fileEdges) && blueprint.fileEdges.length > 0
    ? blueprint.fileEdges
    : mesoEdges;

  const liveDiff = blueprint?.liveDiff;
  const hasDiffScope =
    Boolean(liveDiff) &&
    Array.isArray(liveDiff.touchedNodeIds) &&
    liveDiff.touchedNodeIds.length > 0;

  const scope = hasDiffScope ? liveDiff.source || 'working_tree' : 'full_repo';
  const baseLabel = hasDiffScope ? liveDiff.baseLabel || 'git diff' : 'full repository scan';
  const totalChangedFiles = hasDiffScope
    ? Number(liveDiff.totalChangedFiles ?? liveDiff.touchedNodeIds.length)
    : 0;

  const touchedNodeIdSet = new Set(
    hasDiffScope ? liveDiff.touchedNodeIds : mesoNodes.map((n) => n.id)
  );
  const touchedClusterIdSet = new Set(
    hasDiffScope && Array.isArray(liveDiff.touchedClusterIds) && liveDiff.touchedClusterIds.length > 0
      ? liveDiff.touchedClusterIds
      : clusters.map((c) => c.id)
  );

  const mesoById = new Map(mesoNodes.map((n) => [n.id, n]));
  const clusterById = new Map(clusters.map((c) => [c.id, c]));
  const allNodeIds = mesoNodes.map((n) => n.id);
  const findings = [];
  const seenKeys = new Set();

  function addFinding(item) {
    const key = `${item.severity}|${item.category}|${item.target}|${item.rule || ''}`;
    if (seenKeys.has(key)) return;
    seenKeys.add(key);
    findings.push(item);
  }

  let errorsInScope = 0;
  let cyclesInScope = 0;
  let boundaryViolationsInScope = 0;
  let untestedHubsInScope = 0;
  let godModulesInScope = 0;

  // 1. L1 macro cluster cycles touching scope
  const macroFlow = layoutMacroFlow(clusters, macroEdges, mesoNodes);
  for (const cid of macroFlow.cycleClusterIds) {
    if (!touchedClusterIdSet.has(cid)) continue;
    const cl = clusterById.get(cid);
    cyclesInScope++;
    addFinding({
      severity: 'block',
      category: 'cluster_cycle',
      rule: 'arch/cluster-cycle',
      target: cid,
      clusterId: cid,
      message: `Subsystem "${cl?.name || cid}" participates in a mutual L1 cluster cycle.`,
      fixHint: 'Extract shared types/interfaces into a Foundation cluster so arrows flow one way.',
    });
  }

  // 2. L2 boundary compliance across touched clusters
  for (const cid of touchedClusterIdSet) {
    if (!clusterById.has(cid)) continue;
    const comp = evaluateBoundaryCompliance({
      zoomLevel: 2,
      clusters,
      macroEdges,
      mesoNodes,
      mesoEdges,
      activeClusterId: cid,
      projectName: blueprint?.project || '',
    });
    for (const v of comp.violations) {
      if (hasDiffScope && !touchedNodeIdSet.has(v.sourceId) && !touchedNodeIdSet.has(v.targetId)) {
        continue;
      }
      boundaryViolationsInScope++;
      addFinding({
        severity: 'block',
        category: 'boundary_leak',
        rule: v.rule,
        target: `${v.sourceId}->${v.targetId}`,
        clusterId: cid,
        message: `${v.title}: ${v.failureExplanation}`,
        fixHint: v.fixLabel || 'Insert a Contract interface between Core and Adapter.',
      });
    }
  }

  // 3. Touched node diagnostics, smells, untested hubs & blast radius
  for (const nodeId of touchedNodeIdSet) {
    const node = mesoById.get(nodeId);
    if (!node) continue;
    const ds = summarizeDiagnostics(node.lintDiagnostics ?? []);

    if (ds.errors.length > 0) {
      errorsInScope += ds.errors.length;
      const first = ds.errors[0];
      addFinding({
        severity: 'block',
        category: 'error',
        rule: first.rule,
        target: node.filePath || node.id,
        nodeId: node.id,
        clusterId: node.clusterId,
        message: `${ds.errors.length} error(s) in ${node.name} (first L${first.line}: ${first.message}).`,
        fixHint: 'Fix parser/syntax/type errors before merging.',
      });
    }

    for (const anom of ds.anomalies) {
      const isBlockingAnom =
        anom.rule === 'graph/circular-dependency' || anom.rule === 'graph/broken-import';
      if (anom.rule === 'graph/circular-dependency') cyclesInScope++;
      addFinding({
        severity: isBlockingAnom ? 'block' : 'warn',
        category: isBlockingAnom ? 'anomaly_block' : 'anomaly_warn',
        rule: anom.rule,
        target: node.filePath || node.id,
        nodeId: node.id,
        clusterId: node.clusterId,
        message: `${node.name} (L${anom.line}): ${anom.message}`,
        fixHint:
          anom.rule === 'graph/circular-dependency'
            ? 'Break the cycle by extracting a shared Contract module.'
            : anom.rule === 'graph/broken-import'
              ? 'Repair the broken relative import/dot-source path.'
              : 'Wire this module into a caller or verify it is an intentional runtime entrypoint.',
      });
    }

    if (Array.isArray(node.archSmells) && node.archSmells.includes('god_module')) {
      godModulesInScope++;
      addFinding({
        severity: 'warn',
        category: 'god_module',
        rule: 'arch/god-module',
        target: node.filePath || node.id,
        nodeId: node.id,
        clusterId: node.clusterId,
        message: `${node.name} is flagged as a god_module (${node.lineCount ?? 0} LOC).`,
        fixHint: 'Extract pure policy rules out of I/O orchestration before adding more code here.',
      });
    }

    if (node.testCoverage?.isHighFanInUntested) {
      untestedHubsInScope++;
      addFinding({
        severity: 'warn',
        category: 'untested_hub',
        rule: 'coverage/untested-hub',
        target: node.filePath || node.id,
        nodeId: node.id,
        clusterId: node.clusterId,
        message: `${node.name} has ${node.testCoverage.prodInDegree} production caller(s) with zero linked tests.`,
        fixHint: 'Add focused unit/integration tests covering this module before merging edits.',
      });
    }

    if (hasDiffScope) {
      const blast = computeBlastRadius(node.id, allNodeIds, fileEdges, 'dependency');
      if (blast.hop1Ids.length >= 3) {
        addFinding({
          severity: 'info',
          category: 'high_blast',
          rule: 'impact/high-blast',
          target: node.filePath || node.id,
          nodeId: node.id,
          clusterId: node.clusterId,
          message: `Editing ${node.name} directly impacts ${blast.hop1Ids.length} caller(s) (${blast.hop2Ids.length} transitive).`,
          fixHint: 'Verify caller contracts and run tests covering direct callers.',
        });
      }
    }
  }

  // Sort: block -> warn -> info
  const sevOrder = { block: 0, warn: 1, info: 2 };
  findings.sort((a, b) => (sevOrder[a.severity] ?? 3) - (sevOrder[b.severity] ?? 3));

  const blockCount = findings.filter((f) => f.severity === 'block').length;
  const warnCount = findings.filter((f) => f.severity === 'warn').length;
  const status = blockCount > 0 ? 'block' : warnCount > 0 ? 'warn' : 'pass';

  const summary =
    status === 'block'
      ? `BLOCK — ${blockCount} blocking finding(s), ${warnCount} warning(s) across ${hasDiffScope ? `${totalChangedFiles} changed file(s)` : `${mesoNodes.length} module(s)`}.`
      : status === 'warn'
        ? `WARN — 0 blocking issues, ${warnCount} warning(s) across ${hasDiffScope ? `${totalChangedFiles} changed file(s)` : `${mesoNodes.length} module(s)`}.`
        : `PASS — 0 blocking issues and 0 warnings across ${hasDiffScope ? `${totalChangedFiles} changed file(s)` : `${mesoNodes.length} module(s)`}.`;

  return {
    status,
    scope,
    baseLabel,
    totalChangedFiles,
    summary,
    metrics: {
      blockCount,
      warnCount,
      errorsInScope,
      cyclesInScope,
      boundaryViolationsInScope,
      untestedHubsInScope,
      godModulesInScope,
    },
    findings,
  };
}

/**
 * Simulate a proposed structural change (add nodes, add edges, remove edges) in memory
 * using the exact real `graphPolicy.mjs` rules and return a deterministic Before -> After verdict.
 */
export function simulateGhostProposal(blueprint, rawProposal = {}) {
  const clusters = Array.isArray(blueprint?.clusters) ? blueprint.clusters : [];
  const macroEdges = Array.isArray(blueprint?.macroEdges) ? blueprint.macroEdges : [];
  const mesoNodes = Array.isArray(blueprint?.mesoNodes) ? blueprint.mesoNodes : [];
  const mesoEdges = Array.isArray(blueprint?.mesoEdges) ? blueprint.mesoEdges : [];
  const fileEdges = Array.isArray(blueprint?.fileEdges) ? blueprint.fileEdges : [];

  const rawCluster = String(rawProposal.clusterId ?? rawProposal.cluster_id ?? '').trim();
  if (!rawCluster) {
    return { error: 'Missing required parameter `cluster_id`.' };
  }
  const cluster =
    clusters.find((c) => c.id === rawCluster) ??
    clusters.find((c) => c.id.toLowerCase() === rawCluster.toLowerCase() || c.name.toLowerCase() === rawCluster.toLowerCase());
  if (!cluster) {
    return {
      error: `Cluster "${rawCluster}" not found. Valid cluster IDs: ${clusters.slice(0, 10).map((c) => c.id).join(', ')}.`,
    };
  }

  const title = clampText(rawProposal.title, 100);
  const summary = clampText(rawProposal.summary, 600);
  if (!title) return { error: 'Missing required parameter `title`.' };
  if (!summary) return { error: 'Missing required parameter `summary`.' };

  const rawAddNodes = Array.isArray(rawProposal.addNodes ?? rawProposal.add_nodes)
    ? rawProposal.addNodes ?? rawProposal.add_nodes
    : [];
  const rawAddEdges = Array.isArray(rawProposal.addEdges ?? rawProposal.add_edges)
    ? rawProposal.addEdges ?? rawProposal.add_edges
    : [];
  const rawRemoveEdges = Array.isArray(rawProposal.removeEdges ?? rawProposal.remove_edges)
    ? rawProposal.removeEdges ?? rawProposal.remove_edges
    : [];

  if (rawAddNodes.length > MAX_ADD_NODES) {
    return { error: `Too many proposed nodes (${rawAddNodes.length} > max ${MAX_ADD_NODES}). Split into smaller proposals.` };
  }
  if (rawAddEdges.length > MAX_EDGES || rawRemoveEdges.length > MAX_EDGES) {
    return { error: `Too many proposed edges (max ${MAX_EDGES} add / ${MAX_EDGES} remove per proposal).` };
  }
  if (rawAddNodes.length === 0 && rawAddEdges.length === 0 && rawRemoveEdges.length === 0) {
    return { error: 'Proposal must include at least one entry in add_nodes, add_edges, or remove_edges.' };
  }

  // Normalize & build synthetic added nodes
  const existingIds = new Set(mesoNodes.map((n) => n.id));
  const addNodes = [];
  const syntheticNodes = [];
  for (let i = 0; i < rawAddNodes.length; i++) {
    const item = rawAddNodes[i];
    if (!item || typeof item !== 'object') {
      return { error: `add_nodes[${i}] must be an object with name, file_path/filePath, and kind.` };
    }
    const filePath = toPosix(clampText(item.filePath ?? item.file_path ?? '', 260));
    const name = clampText(item.name || baseName(filePath), 80);
    if (!name || !filePath) {
      return { error: `add_nodes[${i}] requires both \`name\` and \`file_path\`.` };
    }
    const kind = String(item.kind || '').trim();
    if (!VALID_NODE_KINDS.has(kind)) {
      return {
        error: `add_nodes[${i}].kind "${kind}" invalid. Allowed: data_model, contract, logic_core, agent_worker.`,
      };
    }
    const targetClusterId = item.clusterId ?? item.cluster_id ?? cluster.id;
    const nodeCluster =
      clusters.find((c) => c.id === targetClusterId) ??
      clusters.find((c) => c.id.toLowerCase() === String(targetClusterId).toLowerCase());
    if (!nodeCluster) {
      return { error: `add_nodes[${i}].cluster_id "${targetClusterId}" not found.` };
    }

    const baseId = `ghost-${slugId(item.id || filePath || name)}`;
    let id = baseId;
    let suffix = 2;
    while (existingIds.has(id) || addNodes.some((n) => n.id === id)) {
      id = `${baseId}-${suffix++}`;
    }

    const rawIo = Array.isArray(item.externalIo ?? item.external_io)
      ? item.externalIo ?? item.external_io
      : [];
    const externalIo = Array.from(
      new Set(rawIo.map((x) => String(x).toLowerCase()).filter((x) => VALID_IO_KINDS.has(x)))
    );

    const description = clampText(item.description || `Proposed ${kind} module (${filePath}).`, 240);
    addNodes.push({
      id,
      clusterId: nodeCluster.id,
      name,
      filePath,
      kind,
      ...(externalIo.length > 0 ? { externalIo } : {}),
      description,
    });

    syntheticNodes.push({
      id,
      clusterId: nodeCluster.id,
      name,
      displayName: name.toUpperCase(),
      kind,
      position: [4.8, 0, i * 2.1],
      status: 'healthy',
      filePath,
      lineCount: 60,
      description,
      metrics: { throughput: '0 rps', latencyMs: 0, contractCompliance: 100, testPass: 0, testFail: 0 },
      lintDiagnostics: [],
      contractTs: `// proposed: ${filePath}\n`,
      contractJson: { exports: [name.replace(/\.[^.]+$/, '')] },
      sourceCode: `// Proposed ghost module: ${filePath}\n`,
      ast: { functionName: name, entryNodeId: `${id}-e`, nodes: [], edges: [] },
      ...(externalIo.length > 0 ? { externalIo } : {}),
    });
  }

  // Endpoint resolver across existing + newly proposed nodes
  const allCandidates = [...mesoNodes, ...syntheticNodes];
  const byId = new Map(allCandidates.map((n) => [n.id, n]));
  const byPathLower = new Map(allCandidates.map((n) => [toPosix(n.filePath).toLowerCase(), n]));
  const byNameLower = new Map();
  for (const n of allCandidates) {
    const k = String(n.name || '').toLowerCase();
    if (!byNameLower.has(k)) byNameLower.set(k, []);
    byNameLower.get(k).push(n);
  }

  function resolveEndpoint(rawRef, label) {
    const q = String(rawRef || '').trim();
    if (!q) return { error: `${label} cannot be empty.` };
    if (byId.has(q)) return { node: byId.get(q) };
    const norm = toPosix(q).toLowerCase();
    if (byPathLower.has(norm)) return { node: byPathLower.get(norm) };
    const baseKey = baseName(norm).toLowerCase();
    const matches = byNameLower.get(baseKey) ?? [];
    if (matches.length === 1) return { node: matches[0] };
    if (matches.length > 1) {
      return {
        error: `Ambiguous ${label} "${q}". Use exact filePath: ${matches.slice(0, 4).map((m) => m.filePath).join(', ')}.`,
      };
    }
    const hints = allCandidates
      .filter(
        (n) =>
          n.id.toLowerCase().includes(norm) ||
          toPosix(n.filePath).toLowerCase().includes(norm) ||
          n.name.toLowerCase().includes(norm)
      )
      .slice(0, 4)
      .map((n) => n.filePath);
    return {
      error: hints.length
        ? `Unknown ${label} "${q}". Did you mean: ${hints.join(', ')}?`
        : `Unknown ${label} "${q}". Call codespace_list_modules first to inspect real IDs/paths.`,
    };
  }

  const addEdges = [];
  for (let i = 0; i < rawAddEdges.length; i++) {
    const e = rawAddEdges[i];
    if (!e || typeof e !== 'object') {
      return { error: `add_edges[${i}] must be an object with source and target.` };
    }
    const sRes = resolveEndpoint(e.source, `add_edges[${i}].source`);
    if (sRes.error) return { error: sRes.error };
    const tRes = resolveEndpoint(e.target, `add_edges[${i}].target`);
    if (tRes.error) return { error: tRes.error };
    if (sRes.node.id === tRes.node.id) {
      return { error: `add_edges[${i}] cannot create a self-edge on "${sRes.node.name}".` };
    }
    addEdges.push({
      source: sRes.node.id,
      target: tRes.node.id,
      sourceName: sRes.node.name,
      targetName: tRes.node.name,
      sourceClusterId: sRes.node.clusterId,
      targetClusterId: tRes.node.clusterId,
      ...(e.label ? { label: clampText(e.label, 48) } : {}),
    });
  }

  const removeEdges = [];
  for (let i = 0; i < rawRemoveEdges.length; i++) {
    const e = rawRemoveEdges[i];
    if (!e || typeof e !== 'object') {
      return { error: `remove_edges[${i}] must be an object with source and target.` };
    }
    const sRes = resolveEndpoint(e.source, `remove_edges[${i}].source`);
    if (sRes.error) return { error: sRes.error };
    const tRes = resolveEndpoint(e.target, `remove_edges[${i}].target`);
    if (tRes.error) return { error: tRes.error };
    removeEdges.push({
      source: sRes.node.id,
      target: tRes.node.id,
      sourceName: sRes.node.name,
      targetName: tRes.node.name,
      sourceClusterId: sRes.node.clusterId,
      targetClusterId: tRes.node.clusterId,
    });
  }

  const removePairSet = new Set(removeEdges.map((e) => `${e.source}->${e.target}`));

  // ---- BEFORE baseline ----
  const beforeComp = evaluateBoundaryCompliance({
    zoomLevel: 2,
    clusters,
    macroEdges,
    mesoNodes,
    mesoEdges,
    activeClusterId: cluster.id,
    projectName: blueprint?.project || '',
  });
  const beforeClusterNodes = mesoNodes.filter((n) => n.clusterId === cluster.id);
  const beforeClusterEdges = mesoEdges.filter((e) => e.clusterId === cluster.id && !e.isGhost);
  const beforeMesoScc = findDirectedCycleSets(
    beforeClusterNodes.map((n) => n.id),
    beforeClusterEdges
  );
  const beforeMacroFlow = layoutMacroFlow(clusters, macroEdges, mesoNodes);

  // ---- AFTER hypothetical graph ----
  const afterNodes = [...mesoNodes, ...syntheticNodes];
  const afterMesoEdges = mesoEdges.filter((e) => !removePairSet.has(`${e.source}->${e.target}`));
  const afterFileEdges = fileEdges.filter((e) => !removePairSet.has(`${e.source}->${e.target}`));
  const existingMesoPairs = new Set(afterMesoEdges.map((e) => `${e.source}->${e.target}`));
  const existingFilePairs = new Set(afterFileEdges.map((e) => `${e.source}->${e.target}`));

  for (let i = 0; i < addEdges.length; i++) {
    const ae = addEdges[i];
    const pairKey = `${ae.source}->${ae.target}`;
    if (!existingFilePairs.has(pairKey)) {
      afterFileEdges.push({
        source: ae.source,
        target: ae.target,
        sourceClusterId: ae.sourceClusterId,
        targetClusterId: ae.targetClusterId,
      });
      existingFilePairs.add(pairKey);
    }
    if (ae.sourceClusterId === ae.targetClusterId && !existingMesoPairs.has(pairKey)) {
      afterMesoEdges.push({
        id: `ge-${i}-${ae.source}-${ae.target}`,
        layer: 2,
        clusterId: ae.sourceClusterId,
        source: ae.source,
        target: ae.target,
        protocol: 'import',
        throughput: '1 ref',
      });
      existingMesoPairs.add(pairKey);
    }
  }

  // Re-derive macroEdges strictly from afterFileEdges when fileEdges exist
  let afterMacroEdges = macroEdges;
  if (afterFileEdges.length > 0) {
    const macroPairMap = new Map();
    for (const fe of afterFileEdges) {
      const sc = fe.sourceClusterId || byId.get(fe.source)?.clusterId;
      const tc = fe.targetClusterId || byId.get(fe.target)?.clusterId;
      if (!sc || !tc || sc === tc) continue;
      const k = `${sc}->${tc}`;
      if (!macroPairMap.has(k)) {
        macroPairMap.set(k, {
          id: `gme-${sc}-${tc}`,
          layer: 1,
          source: sc,
          target: tc,
          protocol: 'import',
          throughput: '1 ref',
        });
      }
    }
    afterMacroEdges = Array.from(macroPairMap.values());
  }

  const afterComp = evaluateBoundaryCompliance({
    zoomLevel: 2,
    clusters,
    macroEdges: afterMacroEdges,
    mesoNodes: afterNodes,
    mesoEdges: afterMesoEdges,
    activeClusterId: cluster.id,
    projectName: blueprint?.project || '',
  });
  const afterClusterNodes = afterNodes.filter((n) => n.clusterId === cluster.id);
  const afterClusterEdges = afterMesoEdges.filter((e) => e.clusterId === cluster.id && !e.isGhost);
  const afterMesoScc = findDirectedCycleSets(
    afterClusterNodes.map((n) => n.id),
    afterClusterEdges
  );
  const afterMacroFlow = layoutMacroFlow(clusters, afterMacroEdges, afterNodes);

  // Compute exact deltas
  const beforeViolKeys = new Set(beforeComp.violations.map((v) => `${v.rule}|${v.sourceId}->${v.targetId}`));
  const afterViolKeys = new Set(afterComp.violations.map((v) => `${v.rule}|${v.sourceId}->${v.targetId}`));
  const newViolations = afterComp.violations
    .filter((v) => !beforeViolKeys.has(`${v.rule}|${v.sourceId}->${v.targetId}`))
    .map((v) => `${v.title} (${v.rule})`);
  const resolvedViolations = beforeComp.violations
    .filter((v) => !afterViolKeys.has(`${v.rule}|${v.sourceId}->${v.targetId}`))
    .map((v) => `${v.title} (${v.rule})`);

  const newMesoCycles = Array.from(afterMesoScc.cycleNodeIds)
    .filter((id) => !beforeMesoScc.cycleNodeIds.has(id))
    .map((id) => byId.get(id)?.name || id);
  const resolvedMesoCycles = Array.from(beforeMesoScc.cycleNodeIds)
    .filter((id) => !afterMesoScc.cycleNodeIds.has(id))
    .map((id) => byId.get(id)?.name || id);

  const beforeClusterCycleSet = new Set(beforeMacroFlow.cycleClusterIds);
  const afterClusterCycleSet = new Set(afterMacroFlow.cycleClusterIds);
  const newClusterCycles = afterMacroFlow.cycleClusterIds.filter((id) => !beforeClusterCycleSet.has(id));
  const resolvedClusterCycles = beforeMacroFlow.cycleClusterIds.filter((id) => !afterClusterCycleSet.has(id));

  // Blast radius over existing nodes touched by add/remove edges
  const touchedExistingIds = new Set();
  for (const e of [...addEdges, ...removeEdges]) {
    if (existingIds.has(e.source)) touchedExistingIds.add(e.source);
    if (existingIds.has(e.target)) touchedExistingIds.add(e.target);
  }
  const existingNodeIds = mesoNodes.map((n) => n.id);
  const blastEdges = fileEdges.length > 0 ? fileEdges : mesoEdges;
  let maxDirectCallers = 0;
  let untestedTouchedCount = 0;
  const touchedRiskNodes = [];
  for (const id of touchedExistingIds) {
    const node = byId.get(id);
    if (!node) continue;
    const blast = computeBlastRadius(id, existingNodeIds, blastEdges, 'dependency');
    maxDirectCallers = Math.max(maxDirectCallers, blast.hop1Ids.length);
    if (node.testCoverage?.isHighFanInUntested) {
      untestedTouchedCount++;
      touchedRiskNodes.push(`${node.name} (untested, ${blast.hop1Ids.length} callers)`);
    } else if (blast.hop1Ids.length >= 5) {
      touchedRiskNodes.push(`${node.name} (${blast.hop1Ids.length} callers)`);
    }
  }

  let verdictKind = 'approve_ready';
  let headline = 'Clean architectural change — zero new cycles or boundary leaks.';
  let guidance = 'Ready for human visual review on the 3D Ghost Diff canvas before editing disk files.';

  if (newViolations.length > 0 || newMesoCycles.length > 0 || newClusterCycles.length > 0) {
    verdictKind = 'reject_recommended';
    const reasons = [];
    if (newViolations.length > 0) reasons.push(`${newViolations.length} new boundary leak(s)`);
    if (newMesoCycles.length > 0) reasons.push(`${newMesoCycles.length} module(s) in new L2 cycle`);
    if (newClusterCycles.length > 0) reasons.push(`${newClusterCycles.length} cluster(s) in new L1 cycle`);
    headline = `Reject recommended — introduces ${reasons.join(', ')}.`;
    guidance = 'Revise the proposal to depend on a Contract interface instead of creating a cycle or Core -> Adapter leak, then re-run codespace_propose_ghost_diff.';
  } else if (untestedTouchedCount > 0 || maxDirectCallers >= 5) {
    verdictKind = 'warn';
    headline = `Proceed with caution — touches ${touchedRiskNodes.length} high-risk/high-caller module(s).`;
    guidance = 'Add or run focused tests around the touched callers alongside this change.';
  } else if (resolvedViolations.length > 0 || resolvedMesoCycles.length > 0 || resolvedClusterCycles.length > 0) {
    headline = `Improves architecture — resolves ${resolvedViolations.length} leak(s), ${resolvedMesoCycles.length} L2 cycle node(s), ${resolvedClusterCycles.length} L1 cycle cluster(s).`;
  }

  const beforeComplianceScore =
    beforeComp.totalCheckedEdges === 0 ? 100 : beforeComp.score;
  const afterComplianceScore =
    afterComp.totalCheckedEdges === 0 ? 100 : afterComp.score;

  return {
    proposal: {
      clusterId: cluster.id,
      clusterName: cluster.name,
      title,
      summary,
      author: clampText(rawProposal.author || 'mcp-agent', 60),
      addNodes,
      addEdges,
      removeEdges,
    },
    verdict: {
      verdict: verdictKind,
      headline,
      guidance,
      complianceBefore: beforeComplianceScore,
      complianceAfter: afterComplianceScore,
      mesoCyclesBefore: beforeMesoScc.cycleNodeIds.size,
      mesoCyclesAfter: afterMesoScc.cycleNodeIds.size,
      clusterCyclesBefore: beforeMacroFlow.cycleClusterIds.length,
      clusterCyclesAfter: afterMacroFlow.cycleClusterIds.length,
      backEdgesBefore: beforeMacroFlow.backwardEdgeCount,
      backEdgesAfter: afterMacroFlow.backwardEdgeCount,
      newViolations,
      resolvedViolations,
      newMesoCycles,
      resolvedMesoCycles,
      newClusterCycles,
      resolvedClusterCycles,
      blastSummary: {
        touchedExistingCount: touchedExistingIds.size,
        maxDirectCallers,
        untestedTouchedCount,
        riskNodes: touchedRiskNodes.slice(0, 6),
      },
    },
  };
}
