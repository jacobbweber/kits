import path from 'node:path';

const ENTRYPOINT_CLUSTER_NAMES = new Set([
  'app-root',
  'tests',
  'test',
  'spec',
  'specs',
  'controllers',
  'scripts',
  'cli',
  'cmd',
  'entrypoints',
  'migrations',
  'deploy',
  'installer',
  'installers',
  'infra',
  'devops',
]);

function isEntrypointCluster(clusterKey, csProject, unrealTestModNames) {
  if (csProject?.isExecutable || csProject?.isTestProject) return true;
  const lower = String(clusterKey || '').toLowerCase();
  if (ENTRYPOINT_CLUSTER_NAMES.has(lower)) return true;
  if (unrealTestModNames && unrealTestModNames.size > 0) {
    for (const tm of unrealTestModNames) {
      if (lower === tm || lower.startsWith(`${tm}-`)) return true;
    }
  }
  if (
    lower.endsWith('.tests') ||
    lower.endsWith('.test') ||
    lower.endsWith('.cli') ||
    lower.endsWith('-tests') ||
    lower.endsWith('-cli') ||
    /tests$/.test(lower)
  ) {
    return true;
  }
  return false;
}

function isEntrypointFile(baseName, relPosix, info) {
  const lower = String(baseName || '').toLowerCase();
  const relLower = String(relPosix || '').toLowerCase();
  if (
    lower === 'program.cs' ||
    lower === 'startup.cs' ||
    lower === 'vite-env.d.ts' ||
    lower === '__init__.py' ||
    lower === 'conftest.py' ||
    lower === 'lib.rs' ||
    lower === 'main.rs' ||
    lower === 'mod.rs' ||
    lower === 'build.rs' ||
    lower.endsWith('.psm1') ||
    lower.endsWith('.target.cs') ||
    lower.endsWith('.build.cs')
  ) {
    return true;
  }
  if (/^(?:main|index|app)\.[^.]+$/.test(lower)) return true;
  if (/\.(?:test|spec|tests)\.[^.]+$/.test(lower)) return true;
  if (/\.(?:config|rc)\.[a-z0-9]+$/i.test(lower)) return true;
  if (/^test-[^.]+\.ps1$/.test(lower)) return true;
  if (/_(?:tests?|test_support)\.rs$/.test(lower) || /^tests?\.rs$/.test(lower)) return true;
  if (/\/(?:tests?|specs?|deploy|scripts|installers?|benches|examples)\//.test(`/${relLower}`)) return true;
  // Python standalone CLI script entrypoint (`if __name__ == "__main__":`)
  if (
    info?.language === 'python' &&
    /if\s+__name__\s*==\s*['"]__main__['"]\s*:/.test(info.rawContent || '')
  ) {
    return true;
  }
  // C++ translation units (.cpp/.cc/.cxx) with outgoing #includes are compiled by the build system, not #included
  if (
    info?.language === 'cpp' &&
    /\.(?:cpp|cc|cxx)$/i.test(lower) &&
    (info.meta?.includeRefs?.length ?? 0) > 0
  ) {
    return true;
  }
  return false;
}

function countNonCommentCodeLines(rawContent, language) {
  const lines = String(rawContent || '').split(/\r?\n/);
  let count = 0;
  let inBlock = false;
  for (const raw of lines) {
    const trimmed = raw.trim();
    if (!trimmed) continue;
    if (language === 'powershell') {
      if (inBlock) {
        if (trimmed.includes('#>')) inBlock = false;
        continue;
      }
      if (trimmed.startsWith('<#')) {
        if (!trimmed.includes('#>')) inBlock = true;
        continue;
      }
      if (trimmed.startsWith('#')) continue;
    } else if (language === 'python') {
      if (trimmed.startsWith('#')) continue;
    } else {
      if (inBlock) {
        if (trimmed.includes('*/')) inBlock = false;
        continue;
      }
      if (trimmed.startsWith('/*')) {
        if (!trimmed.includes('*/')) inBlock = true;
        continue;
      }
      if (trimmed.startsWith('//')) continue;
    }
    count++;
  }
  return count;
}

/**
 * Pure iterative Tarjan's Strongly Connected Components algorithm.
 * Safe on 50k+ node graphs (no JS recursion stack overflow).
 * Returns only non-trivial SCCs (size >= 2).
 */
function findCyclesTarjan(nodeIds, edges) {
  const adjSet = new Map();
  for (const id of nodeIds) adjSet.set(id, new Set());
  for (const [src, dst] of edges) {
    if (src === dst) continue;
    const set = adjSet.get(src);
    if (set) set.add(dst);
  }
  const adj = new Map();
  for (const [id, set] of adjSet.entries()) {
    adj.set(id, Array.from(set));
  }

  let index = 0;
  const indices = new Map();
  const lowlink = new Map();
  const onStack = new Set();
  const tarjanStack = [];
  const callStack = [];
  const sccs = [];

  for (const startId of nodeIds) {
    if (indices.has(startId)) continue;
    indices.set(startId, index);
    lowlink.set(startId, index);
    index++;
    tarjanStack.push(startId);
    onStack.add(startId);
    callStack.push({ v: startId, i: 0 });

    while (callStack.length > 0) {
      const frame = callStack[callStack.length - 1];
      const neighbors = adj.get(frame.v) || [];
      if (frame.i < neighbors.length) {
        const w = neighbors[frame.i++];
        if (!indices.has(w)) {
          indices.set(w, index);
          lowlink.set(w, index);
          index++;
          tarjanStack.push(w);
          onStack.add(w);
          callStack.push({ v: w, i: 0 });
        } else if (onStack.has(w)) {
          lowlink.set(frame.v, Math.min(lowlink.get(frame.v), indices.get(w)));
        }
      } else {
        callStack.pop();
        if (callStack.length > 0) {
          const parent = callStack[callStack.length - 1].v;
          lowlink.set(parent, Math.min(lowlink.get(parent), lowlink.get(frame.v)));
        }
        if (lowlink.get(frame.v) === indices.get(frame.v)) {
          const comp = [];
          let w;
          do {
            w = tarjanStack.pop();
            onStack.delete(w);
            comp.push(w);
          } while (w !== frame.v);
          if (comp.length >= 2) {
            sccs.push(comp);
          }
        }
      }
    }
  }

  return sccs;
}

function formatCycleLabel(compIds, labelById) {
  const names = compIds.map((id) => labelById.get(id) ?? id).sort();
  if (names.length === 2) {
    return `${names[0]} ↔ ${names[1]}`;
  }
  const shown = names.slice(0, 4);
  if (names.length > 4) {
    return `${shown.join(' → ')} → (+${names.length - 4} more) → ${shown[0]}`;
  }
  return `${shown.join(' → ')} → ${shown[0]}`;
}

export function detectGraphAnomalies({
  allInfos,
  fileEdges,
  clusters = [],
  csProjects = [],
  unrealModules = [],
}) {
  const anomaliesByNodeId = new Map();
  const addAnomaly = (nodeId, diag) => {
    if (!anomaliesByNodeId.has(nodeId)) anomaliesByNodeId.set(nodeId, []);
    anomaliesByNodeId.get(nodeId).push(diag);
  };

  const infoByNodeId = new Map(allInfos.map((i) => [i.nodeId, i]));
  const nameByNodeId = new Map(allInfos.map((i) => [i.nodeId, i.baseName]));
  const csProjectByCluster = new Map(csProjects.map((p) => [p.name, p]));
  const unrealTestModNames = new Set(
    unrealModules.filter((m) => m.isTestModule).map((m) => m.name.toLowerCase())
  );

  // 1. Disconnected / unwired library modules (0 explicit callers + 0 exports in non-entrypoint clusters)
  const explicitInDegree = new Map();
  for (const info of allInfos) explicitInDegree.set(info.nodeId, 0);
  for (const edge of fileEdges) {
    if (edge.isWildcard) continue;
    explicitInDegree.set(
      edge.targetNodeId,
      (explicitInDegree.get(edge.targetNodeId) ?? 0) + 1
    );
  }

  for (const info of allInfos) {
    const csProject = csProjectByCluster.get(info.clusterKey);
    if (isEntrypointCluster(info.clusterKey, csProject, unrealTestModNames)) continue;
    if (isEntrypointFile(info.baseName, info.relPosix, info)) continue;
    if ((explicitInDegree.get(info.nodeId) ?? 0) > 0) continue;
    if ((info.exportedNames?.length ?? 0) > 0) continue;
    if (countNonCommentCodeLines(info.rawContent, info.language) <= 0) continue;

    addAnomaly(info.nodeId, {
      id: `graph-unwired-${info.nodeId}`,
      rule: 'graph/unwired-module',
      severity: 'warning',
      category: 'anomaly',
      line: 1,
      message:
        'Unwired library module: 0 exported symbols and 0 explicit callers (check for typoed declaration keywords or dead file).',
    });
  }

  // 2. Circular dependencies via Tarjan's SCC over EAGER edges only (excludes lazy/TYPE_CHECKING imports)
  const eagerEdges = fileEdges.filter((e) => !e.isLazy);
  const nodeIds = allInfos.map((i) => i.nodeId);
  const directedNodePairs = eagerEdges.map((e) => [e.sourceNodeId, e.targetNodeId]);
  const nodeSccs = findCyclesTarjan(nodeIds, directedNodePairs);
  const cycleMesoEdgeKeys = new Set();

  const nodeToSccIndex = new Map();
  const nodeOrder = new Map(nodeIds.map((id, idx) => [id, idx]));
  const sccDegree = new Map();
  for (const edge of eagerEdges) {
    sccDegree.set(edge.sourceNodeId, (sccDegree.get(edge.sourceNodeId) ?? 0) + 1);
    sccDegree.set(edge.targetNodeId, (sccDegree.get(edge.targetNodeId) ?? 0) + 1);
  }
  nodeSccs.forEach((scc, sccIdx) => {
    const label = formatCycleLabel(scc, nameByNodeId);
    for (const id of scc) {
      nodeToSccIndex.set(id, sccIdx);
    }
    const isGiantCore = scc.length > 25;
    const targetsToFlag = isGiantCore
      ? [...scc]
          .sort(
            (a, b) =>
              (sccDegree.get(b) ?? 0) - (sccDegree.get(a) ?? 0) ||
              (nodeOrder.get(a) ?? 0) - (nodeOrder.get(b) ?? 0)
          )
          .slice(0, 12)
      : scc;
    const message = isGiantCore
      ? `Giant circular dependency core (${scc.length} modules; top 12 hubs flagged): ${label}`
      : `Circular dependency cycle (${scc.length} modules): ${label}`;
    for (const id of targetsToFlag) {
      const info = infoByNodeId.get(id);
      if (!info) continue;
      addAnomaly(id, {
        id: `graph-cycle-${id}`,
        rule: 'graph/circular-dependency',
        severity: 'warning',
        category: 'anomaly',
        line: 1,
        message,
      });
    }
  });
  for (const edge of eagerEdges) {
    const sIdx = nodeToSccIndex.get(edge.sourceNodeId);
    if (sIdx !== undefined && sIdx === nodeToSccIndex.get(edge.targetNodeId)) {
      cycleMesoEdgeKeys.add(`${edge.sourceNodeId}->${edge.targetNodeId}`);
    }
  }

  const clusterIds = clusters.length
    ? clusters
    : Array.from(new Set(allInfos.map((i) => i.clusterKey)));
  const macroPairs = eagerEdges
    .filter((e) => e.sourceCluster !== e.targetCluster)
    .map((e) => [e.sourceCluster, e.targetCluster]);
  const macroSccs = findCyclesTarjan(clusterIds, macroPairs);
  const cycleMacroEdgeKeys = new Set();

  const clusterToSccIndex = new Map();
  macroSccs.forEach((scc, sccIdx) => {
    for (const id of scc) clusterToSccIndex.set(id, sccIdx);
  });
  for (const [src, dst] of macroPairs) {
    const sIdx = clusterToSccIndex.get(src);
    if (sIdx !== undefined && sIdx === clusterToSccIndex.get(dst)) {
      cycleMacroEdgeKeys.add(`${src}->${dst}`);
    }
  }

  // 3. Broken relative imports / dot-source paths & broken .csproj ProjectReferences
  for (const info of allInfos) {
    for (const broken of info.unresolvedRelative ?? []) {
      const line = Math.max(1, Number(broken.line) || 1);
      addAnomaly(info.nodeId, {
        id: `graph-broken-${info.nodeId}-${line}-${broken.spec}`,
        rule: 'graph/broken-import',
        severity: 'warning',
        category: 'anomaly',
        line,
        message: `Broken relative import/path "${broken.spec}" — target file not found.`,
      });
    }
  }

  for (const proj of csProjects) {
    const brokenRefs = (proj.projectRefs ?? []).filter((r) => !r.exists);
    if (brokenRefs.length === 0) continue;
    const anchorInfo = allInfos.find(
      (i) => i.language === 'csharp' && i.clusterKey === proj.name
    );
    if (!anchorInfo) continue;
    for (const ref of brokenRefs) {
      addAnomaly(anchorInfo.nodeId, {
        id: `graph-broken-csproj-${proj.name}-${ref.line}-${path.basename(ref.rawInclude)}`,
        rule: 'graph/broken-import',
        severity: 'warning',
        category: 'anomaly',
        line: 1,
        message: `Broken .csproj ProjectReference "${ref.rawInclude}" — target project not found.`,
      });
    }
  }

  return {
    anomaliesByNodeId,
    cycleMesoEdgeKeys,
    cycleMacroEdgeKeys,
  };
}
