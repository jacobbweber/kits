import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  buildAstGraph,
  buildSnippet,
  toPosix,
} from './scanners/shared.mjs';
import {
  classifyTsKind,
  extractTsModule,
  resolveTsImports,
  TS_EXTS,
} from './scanners/tsAdapter.mjs';
import {
  buildRustIndex,
  classifyRustKind,
  discoverRustCrates,
  extractRustModule,
  matchRustCrate,
  resolveRustImports,
  RUST_EXTS,
} from './scanners/rustAdapter.mjs';
import {
  buildCSharpNamespaceMap,
  classifyCSharpKind,
  CSHARP_EXTS,
  discoverCSharpProjects,
  extractCSharpModule,
  isGeneratedCSharpFile,
  resolveCSharpImports,
} from './scanners/csharpAdapter.mjs';
import {
  classifyCppKind,
  CPP_EXTS,
  discoverUnrealModules,
  extractCppModule,
  isGeneratedCppFile,
  resolveCppImports,
} from './scanners/cppAdapter.mjs';
import {
  batchValidatePowerShellFiles,
  classifyPowerShellKind,
  extractPowerShellModule,
  POWERSHELL_EXTS,
  resolvePowerShellImports,
} from './scanners/powershellAdapter.mjs';
import {
  batchValidatePythonFiles,
  buildPythonIndex,
  classifyPythonKind,
  extractPythonModule,
  PYTHON_EXTS,
  resolvePythonImports,
} from './scanners/pythonAdapter.mjs';
import { detectGraphAnomalies } from './scanners/graphAnomalies.mjs';
import { collectHostToolDiagnostics } from './scanners/hostDiagnostics.mjs';
import {
  computeChurnHotspots,
  computeSeamAndCoverageSummary,
  detectAuthSeams,
  detectBackendRoutes,
  detectDatabaseSeams,
  detectEventBusSeams,
  detectExternalIoSeams,
  detectFrontendSeams,
  resolveEventBusEdges,
  resolveFullStackBridges,
  resolveInterfaceWiring,
  stripCommentsForSeamScan,
  stripLineCommentsOnly,
} from './scanners/seamDetectors.mjs';

const IGNORE_DIRS = new Set([
  'node_modules',
  'dist',
  'dist-portable',
  'build',
  'coverage',
  '.git',
  '.next',
  '.vite',
  'bin',
  'obj',
  '.vs',
  '.idea',
  '.vscode',
  '_archive',
  '.archive',
  'testresults',
  'packages',
  '__pycache__',
  '.venv',
  'venv',
  '.pytest_cache',
  '.mypy_cache',
  'site-packages',
  '.tox',
  'binaries',
  'intermediate',
  'saved',
  'deriveddatacache',
  '.ruff_cache',
  'worktrees',
  '.worktrees',
  'target',
  '.turbo',
  '.cache',
  '.vitest',
  '.generated',
  '.boundary-stubs',
  'vendor',
  'third_party',
  '.pnpm-store',
  '.cargo',
  '.husky',
]);

const IGNORE_DIRS_LOWER = new Set(Array.from(IGNORE_DIRS, (d) => d.toLowerCase()));

const VALID_EXTS = new Set([
  ...TS_EXTS,
  ...CSHARP_EXTS,
  ...CPP_EXTS,
  ...POWERSHELL_EXTS,
  ...PYTHON_EXTS,
  ...RUST_EXTS,
]);

const UNSCANNED_CODE_EXTS = new Set([
  '.swift',
  '.kt',
  '.kts',
  '.go',
  '.java',
  '.rb',
  '.php',
  '.sh',
  '.bash',
  '.zig',
  '.scala',
  '.dart',
  '.lua',
  '.ex',
  '.exs',
  '.sql',
]);

const SEMANTIC_COLORS = {
  data_model: '#f5a623',
  contract: '#00e5ff',
  logic_core: '#8b5cf6',
  agent_worker: '#d946ef',
};

const ARCHETYPES = [
  'state_core',
  'orbital_ring',
  'payments_deck',
  'risk_pipeline',
  'lattice_matrix',
  'agent_swarm',
];

function isUnrealProjectRoot(rootDir) {
  try {
    return fs
      .readdirSync(rootDir)
      .some((name) => name.toLowerCase().endsWith('.uproject'));
  } catch {
    return false;
  }
}

function isTestFilePath(relPosix) {
  const lower = toPosix(relPosix).toLowerCase();
  const base = path.posix.basename(lower);
  if (/(?:^|\/)(?:tests?|__tests__|e2e|spec|specs)\//.test(lower)) return true;
  if (/\.(?:test|spec|tests)\.[^.]+$/.test(base)) return true;
  if (/^test_.*\.py$/.test(base)) return true;
  if (/^test-[^.]+\.ps1$/.test(base)) return true;
  return false;
}

function walkFiles(
  rootDir,
  extraIgnoreDirs = new Set(),
  skipRelPrefixes = [],
  { excludeTests = false, unscannedCounts = null } = {}
) {
  const out = [];
  const lowerIgnores = new Set([
    ...IGNORE_DIRS_LOWER,
    ...Array.from(extraIgnoreDirs, (d) => String(d).toLowerCase()),
  ]);
  const rootAbs = path.resolve(rootDir);

  function visit(dir) {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (lowerIgnores.has(entry.name.toLowerCase())) continue;
        if (excludeTests && /^(?:tests?|__tests__|e2e|spec|specs)$/i.test(entry.name)) {
          continue;
        }
        if (skipRelPrefixes.length > 0) {
          const relLower = toPosix(path.relative(rootAbs, fullPath)).toLowerCase();
          if (skipRelPrefixes.some((p) => relLower === p || relLower.startsWith(`${p}/`))) {
            continue;
          }
        }
        visit(fullPath);
        continue;
      }
      const ext = path.extname(entry.name).toLowerCase();
      if (!VALID_EXTS.has(ext)) {
        if (unscannedCounts && UNSCANNED_CODE_EXTS.has(ext)) {
          unscannedCounts.set(ext, (unscannedCounts.get(ext) ?? 0) + 1);
        }
        continue;
      }
      if (/\.d\.(?:ts|mts|cts)$/i.test(entry.name)) continue;
      if (ext === '.cs' && isGeneratedCSharpFile(entry.name)) continue;
      if (CPP_EXTS.has(ext) && isGeneratedCppFile(entry.name)) continue;
      if (excludeTests) {
        const rel = toPosix(path.relative(rootAbs, fullPath));
        if (isTestFilePath(rel)) continue;
      }
      out.push(fullPath);
    }
  }
  visit(rootDir);
  return out.sort();
}

function isRootConfigFile(name) {
  return /\.(config|rc)\.(ts|js|mjs|cjs)$/i.test(name);
}

function hasSiblingCodeDirs(targetDir, extraIgnoreDirs = new Set(), skipRelPrefixes = []) {
  const lowerIgnores = new Set([
    ...IGNORE_DIRS_LOWER,
    ...Array.from(extraIgnoreDirs, (d) => String(d).toLowerCase()),
  ]);
  for (const entry of fs.readdirSync(targetDir, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const lower = entry.name.toLowerCase();
    if (lower === 'src' || lowerIgnores.has(lower)) {
      continue;
    }
    if (skipRelPrefixes.includes(lower)) continue;
    const found = walkFiles(path.join(targetDir, entry.name), extraIgnoreDirs);
    if (found.length > 0) return true;
  }
  return false;
}

function assignClusterKeys(relPaths) {
  const byTop = new Map();
  for (const rel of relPaths) {
    const parts = rel.split('/');
    const top = parts.length === 1 ? 'app-root' : parts[0];
    if (!byTop.has(top)) byTop.set(top, []);
    byTop.get(top).push({ rel, parts });
  }

  const reservedKeys = new Set(byTop.keys());
  const unwrapped = new Map();

  for (const [top, entries] of byTop.entries()) {
    if (top === 'app-root') {
      for (const e of entries) unwrapped.set(e.rel, 'app-root');
      continue;
    }

    // Peel single-child directory wrappers while no non-config files sit at the wrapper level
    // (preserve semantic top-level buckets like tests/ so tests/Unit stays grouped as tests)
    let prefixDepth = 1;
    const peelAllowed = !['tests', 'test', 'controllers'].includes(top.toLowerCase());
    while (peelAllowed) {
      const hasFilesAtCurrent = entries.some(
        (e) => e.parts.length === prefixDepth + 1 && !isRootConfigFile(e.parts[e.parts.length - 1])
      );
      const childDirs = new Set(
        entries
          .filter((e) => e.parts.length > prefixDepth + 1)
          .map((e) => e.parts[prefixDepth])
      );
      if (!hasFilesAtCurrent && childDirs.size === 1) {
        prefixDepth += 1;
      } else {
        break;
      }
    }

    const wrapperName = entries[0].parts[prefixDepth - 1];
    const directFiles = entries.filter((e) => e.parts.length === prefixDepth + 1);
    const directNonConfigCount = directFiles.filter(
      (e) => !isRootConfigFile(e.parts[e.parts.length - 1])
    ).length;
    const subDirBuckets = new Map();
    for (const e of entries) {
      if (e.parts.length > prefixDepth + 1) {
        const sub = e.parts[prefixDepth];
        if (!subDirBuckets.has(sub)) subDirBuckets.set(sub, []);
        subDirBuckets.get(sub).push(e);
      }
    }

    const multiFileSubDirs = Array.from(subDirBuckets.values()).filter((arr) => arr.length >= 2);
    const isMegaDir = entries.length > 400 && peelAllowed;
    const shouldSplitSubDirs =
      (wrapperName === 'components' && subDirBuckets.size >= 1) ||
      (multiFileSubDirs.length >= 2 && (directNonConfigCount <= 2 || isMegaDir)) ||
      (byTop.size <= 2 && subDirBuckets.size >= 2);

    if (shouldSplitSubDirs) {
      for (const e of directFiles) {
        unwrapped.set(e.rel, wrapperName);
      }
      reservedKeys.add(wrapperName);
      const prefixBase = isMegaDir ? top : wrapperName;
      const shouldRollup = subDirBuckets.size > 16;
      const sortedSubs = Array.from(subDirBuckets.entries()).sort(
        (a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])
      );
      const keptSubs = shouldRollup
        ? sortedSubs.filter(([, arr], idx) => idx < 14 && arr.length >= 10)
        : sortedSubs;
      const keptNames = new Set(keptSubs.map(([sub]) => sub));
      const tailEntries = shouldRollup
        ? sortedSubs.filter(([sub]) => !keptNames.has(sub)).flatMap(([, arr]) => arr)
        : [];

      for (const [sub, subEntries] of keptSubs) {
        const preferred =
          wrapperName === 'components' || isMegaDir
            ? `${prefixBase}-${sub}`
            : sub;
        const key =
          preferred !== wrapperName && reservedKeys.has(preferred)
            ? `${wrapperName}-${sub}`
            : preferred;
        reservedKeys.add(key);
        for (const e of subEntries) {
          unwrapped.set(e.rel, key);
        }
      }
      if (tailEntries.length > 0) {
        const otherKey = `${prefixBase}-other`;
        reservedKeys.add(otherKey);
        for (const e of tailEntries) {
          unwrapped.set(e.rel, otherKey);
        }
      }
    } else {
      for (const e of entries) {
        unwrapped.set(e.rel, wrapperName);
      }
      reservedKeys.add(wrapperName);
    }
  }

  return unwrapped;
}

function prettyClusterName(key, isCodeSpaceSelf = false) {
  if (isCodeSpaceSelf) {
    const codeSpaceOverrides = {
      'app-root': 'App Shell',
      'components-scene': '3D Scene Engine',
      'components-hud': 'HUD Overlay',
      store: 'State Store',
      data: 'Data & Traces',
      types: 'Type Contracts',
      utils: 'Pure Helpers',
    };
    const lower = key.toLowerCase();
    if (codeSpaceOverrides[lower]) return codeSpaceOverrides[lower];
  }
  const lower = key.toLowerCase();
  if (lower === 'app-root') return 'App Root';
  return key
    .replace(/[-_]/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function extractByExtension(absPath, content, psErrorMap, pyErrorMap, { fastTsMode = false } = {}) {
  const ext = path.extname(absPath).toLowerCase();
  if (CSHARP_EXTS.has(ext)) return extractCSharpModule(absPath, content);
  if (CPP_EXTS.has(ext)) return extractCppModule(absPath, content);
  if (RUST_EXTS.has(ext)) return extractRustModule(absPath, content);
  if (POWERSHELL_EXTS.has(ext)) {
    const normKey = toPosix(path.resolve(absPath)).toLowerCase();
    const externalErrors = psErrorMap ? (psErrorMap.get(normKey) ?? []) : null;
    return extractPowerShellModule(absPath, content, externalErrors);
  }
  if (PYTHON_EXTS.has(ext)) {
    const normKey = toPosix(path.resolve(absPath)).toLowerCase();
    const externalErrors = pyErrorMap ? (pyErrorMap.get(normKey) ?? []) : null;
    return extractPythonModule(absPath, content, externalErrors);
  }
  return extractTsModule(absPath, content, { fastMode: fastTsMode });
}

function classifyByLanguage(relPosix, content, extracted) {
  if (extracted.language === 'csharp') return classifyCSharpKind(relPosix, extracted);
  if (extracted.language === 'cpp') return classifyCppKind(relPosix, extracted);
  if (extracted.language === 'rust') return classifyRustKind(relPosix, extracted);
  if (extracted.language === 'powershell') return classifyPowerShellKind(relPosix, extracted);
  if (extracted.language === 'python') return classifyPythonKind(relPosix, extracted);
  return classifyTsKind(relPosix, content, extracted);
}

function resolveDependencies(
  info,
  allInfos,
  srcDir,
  targetDir,
  knownFilesSet,
  unrealModules,
  indices = {}
) {
  if (info.language === 'csharp') {
    return resolveCSharpImports(info, allInfos, indices.csNsMap);
  }
  if (info.language === 'cpp') {
    return resolveCppImports(
      info,
      allInfos,
      knownFilesSet,
      unrealModules,
      srcDir,
      targetDir,
      indices.knownLowerMap
    );
  }
  if (info.language === 'rust') {
    return resolveRustImports(info, indices.rustIndex);
  }
  if (info.language === 'powershell') {
    return resolvePowerShellImports(info, allInfos, knownFilesSet);
  }
  if (info.language === 'python') {
    return resolvePythonImports(
      info,
      allInfos,
      srcDir,
      targetDir,
      knownFilesSet,
      indices.pythonIndex
    );
  }
  return resolveTsImports(info, knownFilesSet, indices.knownLowerMap);
}

function resolveClusterArchetype(key, dominantKind, isCenter, isTestCluster) {
  if (isCenter) return 'state_core';
  if (isTestCluster || /(?:tests?|specs?|unittests?|perftest|benchmark)/i.test(key)) {
    return 'risk_pipeline';
  }
  if (dominantKind === 'contract') return 'orbital_ring';
  if (dominantKind === 'data_model') return 'lattice_matrix';
  if (dominantKind === 'agent_worker') return 'agent_swarm';
  return 'payments_deck';
}

function runGitDetailed(targetDir, args, timeout = 10000, maxBuffer = 16 * 1024 * 1024) {
  try {
    const stdout = execFileSync('git', ['-C', targetDir, ...args], {
      encoding: 'utf8',
      timeout,
      maxBuffer,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    return { ok: true, stdout, stderr: '', timedOut: false, enoent: false };
  } catch (err) {
    const code = err?.code;
    const killed = Boolean(err?.killed) || code === 'ETIMEDOUT';
    const stderr = typeof err?.stderr === 'string'
      ? err.stderr
      : err?.stderr
        ? err.stderr.toString('utf8')
        : '';
    return {
      ok: false,
      stdout: '',
      stderr: stderr.trim(),
      timedOut: killed,
      enoent: code === 'ENOENT',
    };
  }
}

function classifyGitFailure(res, targetDir) {
  if (res.enoent) {
    return 'git CLI not found on PATH';
  }
  if (res.timedOut) {
    return 'git timed out after 10s';
  }
  const stderr = String(res.stderr || '');
  if (/dubious ownership/i.test(stderr)) {
    const safePath = toPosix(targetDir);
    return `Git safe.directory ownership block — run: git config --global --add safe.directory "${safePath}"`;
  }
  if (/not a git repository/i.test(stderr)) {
    return null;
  }
  const firstLine = stderr.split(/\r?\n/).find((l) => l.trim()) || '';
  return firstLine ? firstLine.slice(0, 180) : 'git command failed';
}

function resolveGitContext(targetDir) {
  const topRes = runGitDetailed(targetDir, ['rev-parse', '--show-toplevel'], 10000);
  if (!topRes.ok) {
    return { isRepo: false, topLevel: null, prefix: '', gitError: classifyGitFailure(topRes, targetDir) };
  }
  const topLevel = topRes.stdout.trim();
  if (!topLevel) {
    return { isRepo: false, topLevel: null, prefix: '', gitError: null };
  }
  const prefixRes = runGitDetailed(targetDir, ['rev-parse', '--show-prefix'], 5000);
  const rawPrefix = prefixRes.ok ? prefixRes.stdout.trim() : '';
  const prefix = rawPrefix ? `${toPosix(rawPrefix).replace(/\/+$/, '')}/` : '';
  return { isRepo: true, topLevel, prefix, gitError: null };
}

function stripGitPrefix(gitRelPath, prefix) {
  const norm = toPosix(gitRelPath).replace(/^\.\//, '');
  if (!prefix) return norm;
  const pLower = prefix.toLowerCase();
  if (norm.toLowerCase().startsWith(pLower)) {
    return norm.slice(prefix.length);
  }
  return norm;
}

function extractGitChurnMap(targetDir) {
  const map = new Map();
  const ctx = resolveGitContext(targetDir);
  if (!ctx.isRepo) return map;
  // Fast-exit shallow single-commit clones (no churn history available)
  const shallowRes = runGitDetailed(targetDir, ['rev-parse', '--is-shallow-repository'], 3000);
  if (shallowRes.ok && shallowRes.stdout.trim() === 'true') {
    const cntRes = runGitDetailed(targetDir, ['rev-list', '--count', '--max-count=2', 'HEAD'], 3000);
    if (cntRes.ok && Number(cntRes.stdout.trim()) < 2) return map;
  }
  const logRes = runGitDetailed(
    targetDir,
    ['log', '--since=90.days', '--numstat', '--format=format:---COMMIT---', '-n', '200'],
    10000
  );
  if (!logRes.ok) return map;
  let seenInCommit = new Set();
  for (const rawLine of logRes.stdout.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) continue;
    if (line === '---COMMIT---') {
      seenInCommit = new Set();
      continue;
    }
    const parts = line.split('\t');
    if (parts.length < 3) continue;
    const add = parts[0] === '-' ? 0 : Number(parts[0]) || 0;
    const del = parts[1] === '-' ? 0 : Number(parts[1]) || 0;
    const rawRel = cleanGitPath(parts.slice(2).join('\t'));
    const filePath = stripGitPrefix(rawRel, ctx.prefix).toLowerCase();
    if (!filePath) continue;
    let entry = map.get(filePath);
    if (!entry) {
      entry = { commits90d: 0, linesChanged90d: 0 };
      map.set(filePath, entry);
    }
    entry.linesChanged90d += add + del;
    if (!seenInCommit.has(filePath)) {
      seenInCommit.add(filePath);
      entry.commits90d += 1;
    }
  }
  return map;
}

function emptyLiveDiff(baseLabel = 'No git repo', gitError = null) {
  return {
    source: 'none',
    baseLabel,
    ...(gitError ? { gitError } : {}),
    totalChangedFiles: 0,
    totalAdditions: 0,
    totalDeletions: 0,
    files: [],
    touchedClusterIds: [],
    touchedNodeIds: [],
    addedNodeIds: [],
    modifiedNodeIds: [],
    riskSummary: {
      errorsInDiff: 0,
      anomaliesInDiff: 0,
      cyclesInDiff: 0,
      highBlastFiles: [],
    },
  };
}

function cleanGitPath(rawPath) {
  let p = String(rawPath || '').trim();
  if (p.includes(' -> ')) {
    p = p.split(' -> ').pop().trim();
  }
  if (p.startsWith('"') && p.endsWith('"')) {
    p = p.slice(1, -1).replace(/\\"/g, '"');
  }
  return toPosix(p);
}

function parseNumstatMap(raw, prefix = '') {
  const map = new Map();
  for (const line of String(raw || '').split(/\r?\n/)) {
    if (!line.trim()) continue;
    const parts = line.split('\t');
    if (parts.length < 3) continue;
    const add = parts[0] === '-' ? 0 : parseInt(parts[0], 10) || 0;
    const del = parts[1] === '-' ? 0 : parseInt(parts[1], 10) || 0;
    const fp = stripGitPrefix(cleanGitPath(parts.slice(2).join('\t')), prefix);
    if (!fp) continue;
    const key = fp.toLowerCase();
    const prev = map.get(key) ?? { additions: 0, deletions: 0 };
    map.set(key, { additions: prev.additions + add, deletions: prev.deletions + del });
  }
  return map;
}

function buildDiffSummary({
  source,
  baseLabel,
  rawEntries,
  mesoNodes,
  inDegree,
  currentBranch,
  baseBranch,
  aheadCount,
}) {
  // Sort: code files mapped to blueprint nodes first, then largest line churn
  const sorted = [...rawEntries].sort((a, b) => {
    const aMapped = a.nodeId ? 1 : 0;
    const bMapped = b.nodeId ? 1 : 0;
    if (aMapped !== bMapped) return bMapped - aMapped;
    return b.additions + b.deletions - (a.additions + a.deletions) || a.filePath.localeCompare(b.filePath);
  });

  const touchedClusterSet = new Set();
  const touchedNodeSet = new Set();
  const addedNodeIds = [];
  const modifiedNodeIds = [];
  const clusterStats = {};
  let totalAdditions = 0;
  let totalDeletions = 0;

  for (const entry of sorted) {
    totalAdditions += entry.additions;
    totalDeletions += entry.deletions;
    if (entry.clusterId) {
      touchedClusterSet.add(entry.clusterId);
      let st = clusterStats[entry.clusterId];
      if (!st) {
        st = {
          total: 0,
          added: 0,
          modified: 0,
          deleted: 0,
          additions: 0,
          deletions: 0,
          errors: 0,
          cycles: 0,
        };
        clusterStats[entry.clusterId] = st;
      }
      st.total += 1;
      if (entry.changeType === 'added') st.added += 1;
      else if (entry.changeType === 'deleted') st.deleted += 1;
      else st.modified += 1;
      st.additions += entry.additions;
      st.deletions += entry.deletions;
    }
    if (entry.nodeId) {
      touchedNodeSet.add(entry.nodeId);
      if (entry.changeType === 'added') addedNodeIds.push(entry.nodeId);
      else if (entry.changeType === 'modified') modifiedNodeIds.push(entry.nodeId);
    }
  }

  let errorsInDiff = 0;
  let anomaliesInDiff = 0;
  let cyclesInDiff = 0;
  const highBlastFiles = [];
  for (const node of mesoNodes) {
    if (!touchedNodeSet.has(node.id)) continue;
    let hasCycle = false;
    let nodeErrors = 0;
    for (const d of node.lintDiagnostics || []) {
      if (d.severity === 'error') {
        errorsInDiff++;
        nodeErrors++;
      } else if (d.category === 'anomaly' || String(d.rule || '').startsWith('graph/')) {
        anomaliesInDiff++;
        if (d.rule === 'graph/circular-dependency') hasCycle = true;
      }
    }
    if (hasCycle) cyclesInDiff++;
    const st = node.clusterId ? clusterStats[node.clusterId] : null;
    if (st) {
      if (nodeErrors > 0) st.errors += nodeErrors;
      if (hasCycle) st.cycles += 1;
    }
    if ((inDegree.get(node.id) ?? 0) >= 3) {
      highBlastFiles.push(node.name);
    }
  }

  return {
    source,
    baseLabel,
    ...(currentBranch ? { currentBranch } : {}),
    ...(baseBranch ? { baseBranch } : {}),
    ...(typeof aheadCount === 'number' ? { aheadCount } : {}),
    totalChangedFiles: sorted.length,
    totalAdditions,
    totalDeletions,
    files: sorted.slice(0, 60),
    clusterStats,
    touchedClusterIds: Array.from(touchedClusterSet),
    touchedNodeIds: Array.from(touchedNodeSet),
    addedNodeIds,
    modifiedNodeIds,
    riskSummary: {
      errorsInDiff,
      anomaliesInDiff,
      cyclesInDiff,
      highBlastFiles: highBlastFiles.slice(0, 8),
    },
  };
}

function detectBaseBranch(targetDir) {
  const refExists = (ref) => runGitDetailed(targetDir, ['rev-parse', '--verify', '--quiet', ref], 3000).ok;
  const symRes = runGitDetailed(targetDir, ['symbolic-ref', '--quiet', '--short', 'refs/remotes/origin/HEAD'], 3000);
  if (symRes.ok && symRes.stdout.trim()) {
    const remoteDefault = symRes.stdout.trim();
    const localCandidate = remoteDefault.replace(/^origin\//, '');
    if (localCandidate && refExists(`refs/heads/${localCandidate}`)) {
      return localCandidate;
    }
    if (refExists(`refs/remotes/${remoteDefault}`)) {
      return remoteDefault;
    }
  }
  const candidates = ['main', 'master', 'origin/main', 'origin/master', 'develop', 'origin/develop'];
  for (const cand of candidates) {
    const fullRef = cand.startsWith('origin/') ? `refs/remotes/${cand}` : `refs/heads/${cand}`;
    if (refExists(fullRef)) return cand;
  }
  return null;
}

function extractLiveGitDiff(targetDir, mesoNodes, mesoEdges, fileEdges) {
  const ctx = resolveGitContext(targetDir);
  if (!ctx.isRepo) {
    return emptyLiveDiff(ctx.gitError ? 'Git error' : 'No git repo', ctx.gitError);
  }

  const runGit = (args, timeout = 10000) => {
    const res = runGitDetailed(targetDir, args, timeout);
    return res.ok ? res.stdout : null;
  };

  const statusRes = runGitDetailed(targetDir, ['status', '--porcelain', '-unormal'], 10000);
  if (!statusRes.ok) {
    const errMsg = classifyGitFailure(statusRes, targetDir) || 'git status failed';
    return emptyLiveDiff('Git error', errMsg);
  }
  const porcelain = statusRes.stdout;

  const mesoByPath = new Map(
    mesoNodes.map((n) => [toPosix(n.filePath).toLowerCase(), n])
  );
  const allEdges = Array.isArray(fileEdges) && fileEdges.length > 0 ? fileEdges : mesoEdges;
  const inDegree = new Map();
  for (const e of allEdges) {
    const tgt = e.target;
    if (!tgt) continue;
    inDegree.set(tgt, (inDegree.get(tgt) ?? 0) + 1);
  }

  const curBranchRaw = (runGit(['rev-parse', '--abbrev-ref', 'HEAD'], 3000) || '').trim();
  const currentBranch = curBranchRaw || undefined;
  const baseBranch = detectBaseBranch(targetDir) || undefined;

  let source = 'working_tree';
  let baseLabel = 'Working tree vs HEAD';
  const rawEntries = [];
  const untrackedEntries = [];

  const statusLines = porcelain.split(/\r?\n/).filter((l) => l.length >= 4);
  if (statusLines.length > 0) {
    const numstatRaw =
      runGit(['diff', '--numstat', 'HEAD']) ?? runGit(['diff', '--numstat']) ?? '';
    const numstatMap = parseNumstatMap(numstatRaw, ctx.prefix);
    const seenPaths = new Set();

    for (const line of statusLines) {
      const xy = line.slice(0, 2);
      const rawPath = line.slice(3);
      const filePath = stripGitPrefix(cleanGitPath(rawPath), ctx.prefix);
      if (!filePath) continue;
      const lower = filePath.toLowerCase();
      if (seenPaths.has(lower)) continue;
      seenPaths.add(lower);

      const x = xy[0];
      const y = xy[1];
      const isUntracked = xy === '??';
      const isDeleted = x === 'D' || y === 'D';
      const isAdded = isUntracked || x === 'A' || y === 'A';
      const changeType = isDeleted ? 'deleted' : isAdded ? 'added' : 'modified';
      const staged = !isUntracked && x !== ' ' && x !== '?';
      const node = mesoByPath.get(lower);
      const stats = numstatMap.get(lower);
      const additions = stats
        ? stats.additions
        : isUntracked && node
          ? node.lineCount ?? 0
          : 0;
      const deletions = stats ? stats.deletions : 0;

      const entry = {
        filePath,
        nodeId: node?.id,
        clusterId: node?.clusterId,
        changeType,
        additions,
        deletions,
        staged,
      };
      rawEntries.push(entry);
      if (isUntracked) untrackedEntries.push(entry);
    }
  } else {
    const headMeta = runGit(['log', '-1', '--format=%h%x1f%s'], 5000);
    if (!headMeta || !headMeta.trim()) {
      return emptyLiveDiff('Clean working tree (no commits)');
    }
    const [shaRaw, msgRaw] = headMeta.trim().split('\x1f');
    const sha = shaRaw || 'HEAD';
    const msgShort = (msgRaw || '').slice(0, 48);
    source = 'last_commit';
    baseLabel = msgShort ? `Last commit ${sha} · ${msgShort}` : `Last commit ${sha}`;

    const nsRaw = runGit(['show', '--numstat', '--format=', 'HEAD']) ?? '';
    const numstatMap = parseNumstatMap(nsRaw, ctx.prefix);
    const nameStatusRaw = runGit(['show', '--name-status', '--format=', 'HEAD']) ?? '';
    const seenPaths = new Set();

    for (const line of nameStatusRaw.split(/\r?\n/)) {
      if (!line.trim()) continue;
      const cols = line.split('\t');
      const code = (cols[0] || 'M')[0];
      const rawPath = cols.length >= 3 ? cols[2] : cols[1];
      const filePath = stripGitPrefix(cleanGitPath(rawPath), ctx.prefix);
      if (!filePath) continue;
      const lower = filePath.toLowerCase();
      if (seenPaths.has(lower)) continue;
      seenPaths.add(lower);

      const changeType =
        code === 'A' ? 'added' : code === 'D' ? 'deleted' : 'modified';
      const node = mesoByPath.get(lower);
      const stats = numstatMap.get(lower) ?? { additions: 0, deletions: 0 };

      rawEntries.push({
        filePath,
        nodeId: node?.id,
        clusterId: node?.clusterId,
        changeType,
        additions: stats.additions,
        deletions: stats.deletions,
        staged: true,
      });
    }
  }

  let branchDiff = null;
  let aheadCount;
  const baseShort = baseBranch ? baseBranch.replace(/^origin\//, '') : '';
  if (baseBranch && (!currentBranch || currentBranch === 'HEAD' || currentBranch !== baseShort)) {
    const mbRaw = runGit(['merge-base', 'HEAD', baseBranch], 10000);
    const mergeBase = (mbRaw || '').trim();
    if (mergeBase) {
      const aheadRaw = runGit(['rev-list', '--count', `${mergeBase}..HEAD`], 5000);
      aheadCount = aheadRaw ? Number(aheadRaw.trim()) || 0 : 0;
      const branchEntries = [];
      const seenBranch = new Set();
      const bNsRaw = runGit(['diff', '--numstat', mergeBase]) ?? '';
      const bNumstat = parseNumstatMap(bNsRaw, ctx.prefix);
      const bNameStatus = runGit(['diff', '--name-status', mergeBase]) ?? '';
      for (const line of bNameStatus.split(/\r?\n/)) {
        if (!line.trim()) continue;
        const cols = line.split('\t');
        const code = (cols[0] || 'M')[0];
        const rawPath = cols.length >= 3 ? cols[2] : cols[1];
        const filePath = stripGitPrefix(cleanGitPath(rawPath), ctx.prefix);
        if (!filePath) continue;
        const lower = filePath.toLowerCase();
        if (seenBranch.has(lower)) continue;
        seenBranch.add(lower);
        const changeType = code === 'A' ? 'added' : code === 'D' ? 'deleted' : 'modified';
        const node = mesoByPath.get(lower);
        const stats = bNumstat.get(lower) ?? { additions: 0, deletions: 0 };
        branchEntries.push({
          filePath,
          nodeId: node?.id,
          clusterId: node?.clusterId,
          changeType,
          additions: stats.additions,
          deletions: stats.deletions,
          staged: true,
        });
      }
      for (const uEntry of untrackedEntries) {
        const lower = uEntry.filePath.toLowerCase();
        if (seenBranch.has(lower)) continue;
        seenBranch.add(lower);
        branchEntries.push(uEntry);
      }
      const displayCur = currentBranch && currentBranch !== 'HEAD' ? currentBranch : 'HEAD';
      const hasWt = statusLines.length > 0;
      const branchLabel = hasWt
        ? `${displayCur} vs ${baseBranch} (${aheadCount} commit(s) + working tree)`
        : `${displayCur} vs ${baseBranch} (${aheadCount} commit(s))`;
      if (branchEntries.length > 0 || aheadCount > 0) {
        branchDiff = buildDiffSummary({
          source: 'branch',
          baseLabel: branchLabel,
          rawEntries: branchEntries,
          mesoNodes,
          inDegree,
          currentBranch: displayCur,
          baseBranch,
          aheadCount,
        });
      }
    }
  }

  const summary = buildDiffSummary({
    source,
    baseLabel,
    rawEntries,
    mesoNodes,
    inDegree,
    currentBranch,
    baseBranch,
    aheadCount,
  });

  if (branchDiff) {
    summary.branchDiff = branchDiff;
  }

  return summary;
}

function extractRealGitHistory(targetDir, clusters, mesoNodes) {
  const ctx = resolveGitContext(targetDir);
  if (!ctx.isRepo) return [];
  const logRes = runGitDetailed(
    targetDir,
    [
      'log',
      '--reverse',
      '--max-count=8',
      '--format=__COMMIT__%x1f%h%x1f%ar%x1f%an%x1f%s',
      '--name-status',
    ],
    10000
  );
  if (!logRes.ok) return [];

  const trimmed = logRes.stdout.trim();
  if (!trimmed) return [];

  const blocks = trimmed.split('__COMMIT__\x1f').filter(Boolean);
  if (blocks.length === 0) return [];

  const mesoByPath = new Map(
    mesoNodes.map((n) => [toPosix(n.filePath).toLowerCase(), n])
  );
  const allClusterIds = clusters.map((c) => c.id);
  const allMesoIds = mesoNodes.map((n) => n.id);

  const snapshots = [];
  const cumulativeMeso = new Set();
  const cumulativeClusters = new Set();

  // Seed baseline with files already present at parent of the oldest commit in the window
  const firstSha = blocks[0]?.split('\x1f')[0];
  if (firstSha) {
    const treeRes = runGitDetailed(targetDir, ['ls-tree', '-r', '--name-only', `${firstSha}^`], 5000);
    if (treeRes.ok) {
      for (const relLine of treeRes.stdout.split(/\r?\n/)) {
        const clean = relLine.trim();
        if (!clean) continue;
        const rel = stripGitPrefix(clean, ctx.prefix);
        const node = mesoByPath.get(rel.toLowerCase());
        if (!node) continue;
        cumulativeMeso.add(node.id);
        cumulativeClusters.add(node.clusterId);
      }
    }
  }

  blocks.forEach((block, idx) => {
    const lines = block.split(/\r?\n/).filter(Boolean);
    if (lines.length === 0) return;
    const headerParts = lines[0].split('\x1f');
    const sha = headerParts[0] || `c${idx + 1}`;
    const age = headerParts[1] || '';
    const author = headerParts[2] || 'unknown';
    const message = headerParts[3] || '';

    const addedMeso = [];
    const addedClusters = [];
    const touchedFiles = lines.slice(1);

    for (const line of touchedFiles) {
      const cols = line.split('\t');
      const filePart = cols.length >= 3 ? cols[2] : cols[1];
      if (!filePart) continue;
      const rel = stripGitPrefix(cleanGitPath(filePart), ctx.prefix);
      const node = mesoByPath.get(rel.toLowerCase());
      if (!node) continue;
      if (!cumulativeMeso.has(node.id)) {
        cumulativeMeso.add(node.id);
        addedMeso.push(node.id);
      }
      if (!cumulativeClusters.has(node.clusterId)) {
        cumulativeClusters.add(node.clusterId);
        addedClusters.push(node.clusterId);
      }
    }

    const isLast = idx === blocks.length - 1;
    if (isLast) {
      for (const id of allMesoIds) {
        if (!cumulativeMeso.has(id)) {
          cumulativeMeso.add(id);
          addedMeso.push(id);
        }
      }
      for (const id of allClusterIds) {
        if (!cumulativeClusters.has(id)) {
          cumulativeClusters.add(id);
          addedClusters.push(id);
        }
      }
    }

    snapshots.push({
      index: snapshots.length,
      shortLabel: isLast ? 'HEAD' : sha,
      sha,
      age,
      author,
      message,
      architecturalNote: isLast
        ? `HEAD snapshot shows all ${allClusterIds.length} cluster(s) and ${allMesoIds.length} scanned module(s).`
        : `Real git commit touching ${touchedFiles.length} file(s); ${cumulativeMeso.size}/${allMesoIds.length} current module(s) present.`,
      visibleClusterIds: Array.from(cumulativeClusters),
      addedClusterIds: addedClusters,
      visibleMesoIds: Array.from(cumulativeMeso),
      addedMesoIds: addedMeso,
    });
  });

  return snapshots;
}

function matchCSharpProject(absPath, csProjects) {
  const dirNormLower = toPosix(path.dirname(path.resolve(absPath))).toLowerCase();
  for (const proj of csProjects) {
    const pLower = proj.dirNorm.toLowerCase();
    if (dirNormLower === pLower || dirNormLower.startsWith(`${pLower}/`)) {
      return proj;
    }
  }
  return null;
}

const MESO_TIER_ORDER = {
  contract: 0,
  data_model: 1,
  logic_core: 2,
  agent_worker: 3,
};

function getDiagnosticSortRank(d) {
  if (d.severity === 'error') return 0;
  if (d.category === 'anomaly' || (typeof d.rule === 'string' && d.rule.startsWith('graph/'))) {
    return 1;
  }
  return 2;
}

function mergeDiagnostics(existing, incoming, cap = 12) {
  const seen = new Set();
  const combined = [];
  for (const d of [...existing, ...incoming]) {
    if (!d) continue;
    const dedupKey = `${d.rule}|${d.severity}|${d.line}|${d.message}`;
    if (seen.has(dedupKey)) continue;
    seen.add(dedupKey);
    combined.push(d);
  }
  combined.sort((a, b) => getDiagnosticSortRank(a) - getDiagnosticSortRank(b) || (a.line - b.line));
  return combined.slice(0, cap);
}

export function scanRepository(targetDirInput, options = {}) {
  const targetDir = path.resolve(targetDirInput || process.cwd());
  const isCodeSpaceSelf =
    path.basename(targetDir).toLowerCase() === 'codespace' &&
    fs.existsSync(path.join(targetDir, 'src', 'components', 'scene'));
  const excludeTests = Boolean(options.excludeTests);
  const isUnreal = isUnrealProjectRoot(targetDir);
  const extraIgnores = isUnreal ? new Set(['content', 'runs']) : new Set();
  const skipRelPrefixes = isUnreal ? ['docs/reference'] : [];
  const effectiveIgnoreDirs = new Set([...IGNORE_DIRS_LOWER, ...extraIgnores]);
  const unscannedCounts = new Map();

  const candidateSrcDir = path.join(targetDir, 'src');
  const hasSrcDir =
    fs.existsSync(candidateSrcDir) && fs.statSync(candidateSrcDir).isDirectory();
  let srcDir = targetDir;
  let files = [];

  if (hasSrcDir) {
    const srcFiles = walkFiles(candidateSrcDir, extraIgnores, [], {
      excludeTests,
      unscannedCounts: null,
    });
    if (
      srcFiles.length > 0 &&
      !hasSiblingCodeDirs(targetDir, extraIgnores, skipRelPrefixes)
    ) {
      srcDir = candidateSrcDir;
      files = srcFiles;
      // Still count unscanned code extensions under srcDir
      walkFiles(candidateSrcDir, extraIgnores, [], { excludeTests, unscannedCounts });
    }
  }
  if (files.length === 0) {
    files = walkFiles(targetDir, extraIgnores, skipRelPrefixes, {
      excludeTests,
      unscannedCounts,
    }).filter((f) => {
      if (!hasSrcDir) return true;
      const rel = toPosix(path.relative(targetDir, f));
      if (!rel.includes('/') && isRootConfigFile(path.basename(f))) return false;
      return true;
    });
  }

  if (files.length === 0) {
    throw new Error(`No source files found under ${targetDir}`);
  }

  const tsFileCount = files.reduce(
    (c, f) => (TS_EXTS.has(path.extname(f).toLowerCase()) ? c + 1 : c),
    0
  );
  const compactMode = files.length > 2500;
  const fastTsMode = tsFileCount > 2500;

  const csProjects = discoverCSharpProjects(targetDir, effectiveIgnoreDirs);
  const csProjectByCluster = new Map(csProjects.map((p) => [p.name, p]));
  const csProjectByPathLower = new Map(
    csProjects.map((p) => [p.csprojPath.toLowerCase(), p])
  );
  const rustCrates = discoverRustCrates(targetDir, effectiveIgnoreDirs);
  const rustFileCountByCrate = new Map();
  for (const f of files) {
    if (!RUST_EXTS.has(path.extname(f).toLowerCase())) continue;
    const crate = matchRustCrate(f, rustCrates);
    if (crate) {
      rustFileCountByCrate.set(crate.name, (rustFileCountByCrate.get(crate.name) ?? 0) + 1);
    }
  }
  const rustClusterKeyForFile = (absPath, crate) => {
    const count = rustFileCountByCrate.get(crate.name) ?? 0;
    if (count <= 20) return crate.name;
    const relCrate = toPosix(path.relative(crate.dirNorm.replace(/\//g, path.sep), absPath));
    const parts = relCrate.split('/');
    if (parts.length >= 3 && parts[0].toLowerCase() === 'src') {
      return `${crate.name}-${parts[1]}`;
    }
    return crate.name;
  };
  const unrealModules = discoverUnrealModules(targetDir, effectiveIgnoreDirs);
  const unrealFileCountByMod = new Map();
  const matchUnrealModule = (absPath) => {
    const normLower = toPosix(path.resolve(absPath)).toLowerCase();
    for (const mod of unrealModules) {
      const mLower = mod.dirNorm.toLowerCase();
      if (normLower.startsWith(`${mLower}/`)) return mod;
    }
    return null;
  };
  for (const f of files) {
    const mod = matchUnrealModule(f);
    if (mod) {
      unrealFileCountByMod.set(mod.name, (unrealFileCountByMod.get(mod.name) ?? 0) + 1);
    }
  }
  const unrealClusterKeyForFile = (absPath, mod) => {
    const modFileCount = unrealFileCountByMod.get(mod.name) ?? 0;
    if (modFileCount <= 20) return mod.name;
    const relMod = toPosix(path.relative(mod.dirNorm.replace(/\//g, path.sep), absPath));
    const parts = relMod.split('/');
    if (
      parts.length >= 3 &&
      (parts[0].toLowerCase() === 'public' || parts[0].toLowerCase() === 'private')
    ) {
      return `${mod.name}-${parts[1]}`;
    }
    return mod.name;
  };

  const knownFilesSet = new Set(files.map((f) => toPosix(path.resolve(f))));
  const relByAbs = new Map(
    files.map((f) => [f, toPosix(path.relative(srcDir, f))])
  );
  const clusterKeyByRel = assignClusterKeys(Array.from(relByAbs.values()));
  const parsedByPath = new Map();
  const clusterFiles = new Map();
  const psFiles = files.filter((f) =>
    POWERSHELL_EXTS.has(path.extname(f).toLowerCase())
  );
  const psErrorMap = batchValidatePowerShellFiles(psFiles);
  const pyFiles = files.filter((f) =>
    PYTHON_EXTS.has(path.extname(f).toLowerCase())
  );
  const pyErrorMap = batchValidatePythonFiles(pyFiles);

  for (const absPath of files) {
    let content;
    try {
      content = fs.readFileSync(absPath, 'utf8');
    } catch (err) {
      if (err && (err.code === 'ENOENT' || err.code === 'EACCES' || err.code === 'EBUSY')) {
        continue;
      }
      throw err;
    }

    const norm = toPosix(path.resolve(absPath));
    const relPosix = relByAbs.get(absPath);
    const displayRel = toPosix(path.relative(targetDir, absPath));
    const extracted = extractByExtension(absPath, content, psErrorMap, pyErrorMap, {
      fastTsMode,
    });
    const matchedProj =
      extracted.language === 'csharp' ? matchCSharpProject(absPath, csProjects) : null;
    const matchedCrate =
      !matchedProj && extracted.language === 'rust' ? matchRustCrate(absPath, rustCrates) : null;
    const matchedUeMod =
      !matchedProj && !matchedCrate && unrealModules.length > 0
        ? matchUnrealModule(absPath)
        : null;
    const clusterKey = matchedProj
      ? matchedProj.name
      : matchedCrate
        ? rustClusterKeyForFile(absPath, matchedCrate)
        : matchedUeMod
          ? unrealClusterKeyForFile(absPath, matchedUeMod)
          : (clusterKeyByRel.get(relPosix) ?? 'app-root');
    const kind = classifyByLanguage(relPosix, content, extracted);
    const nodeId = `file-${relPosix.replace(/[^a-zA-Z0-9]/g, '-').toLowerCase()}`;

    parsedByPath.set(norm, {
      absPath,
      norm,
      relPosix,
      displayRel,
      clusterKey,
      kind,
      nodeId,
      baseName: path.basename(absPath),
      rawContent: content,
      unresolvedRelative: [],
      ...extracted,
    });

    if (!clusterFiles.has(clusterKey)) clusterFiles.set(clusterKey, []);
    clusterFiles.get(clusterKey).push(norm);
  }

  if (parsedByPath.size === 0) {
    throw new Error(`No readable source files found under ${srcDir}`);
  }

  const allInfos = Array.from(parsedByPath.values());
  const knownLowerMap = new Map();
  for (const norm of knownFilesSet) {
    knownLowerMap.set(norm.toLowerCase(), norm);
  }
  const indices = {
    knownLowerMap,
    pythonIndex: pyFiles.length > 0 ? buildPythonIndex(knownFilesSet) : null,
    csNsMap: allInfos.some((i) => i.language === 'csharp')
      ? buildCSharpNamespaceMap(allInfos)
      : null,
    rustIndex:
      rustCrates.length > 0 || allInfos.some((i) => i.language === 'rust')
        ? buildRustIndex(knownFilesSet, rustCrates)
        : null,
  };
  const macroEdgeSet = new Map();
  const mesoEdgeSet = new Set();
  const mesoEdges = [];
  const fileEdges = [];
  const degreeByCluster = new Map();
  const outDegreeByNode = new Map();
  const inDegreeByNode = new Map();

  for (const info of allInfos) {
    degreeByCluster.set(info.clusterKey, degreeByCluster.get(info.clusterKey) ?? 0);
    const depResult = resolveDependencies(
      info,
      allInfos,
      srcDir,
      targetDir,
      knownFilesSet,
      unrealModules,
      indices
    );
    const resolvedTargets = Array.isArray(depResult)
      ? depResult.map((norm) => ({ norm, isWildcard: false }))
      : (depResult?.targets ?? []);
    info.unresolvedRelative = Array.isArray(depResult)
      ? []
      : (depResult?.unresolvedRelative ?? []);

    for (const entry of resolvedTargets) {
      const resolvedNorm = typeof entry === 'string' ? entry : entry.norm;
      const isWildcard = typeof entry === 'string' ? false : Boolean(entry.isWildcard);
      const isLazy = typeof entry === 'string' ? false : Boolean(entry.isLazy);
      const targetInfo = parsedByPath.get(resolvedNorm);
      if (!targetInfo || info.nodeId === targetInfo.nodeId) continue;

      fileEdges.push({
        sourceNodeId: info.nodeId,
        targetNodeId: targetInfo.nodeId,
        sourceCluster: info.clusterKey,
        targetCluster: targetInfo.clusterKey,
        isWildcard,
        isLazy,
      });

      outDegreeByNode.set(info.nodeId, (outDegreeByNode.get(info.nodeId) ?? 0) + 1);
      inDegreeByNode.set(targetInfo.nodeId, (inDegreeByNode.get(targetInfo.nodeId) ?? 0) + 1);

      if (info.clusterKey !== targetInfo.clusterKey) {
        const edgeKey = `${info.clusterKey}->${targetInfo.clusterKey}`;
        if (!macroEdgeSet.has(edgeKey)) {
          macroEdgeSet.set(edgeKey, {
            id: `me-scan-${macroEdgeSet.size}`,
            layer: 1,
            source: info.clusterKey,
            target: targetInfo.clusterKey,
            protocol: info.macroProtocol || 'Import',
            throughput: 'static',
            color: SEMANTIC_COLORS[info.kind],
          });
        }
        degreeByCluster.set(
          info.clusterKey,
          (degreeByCluster.get(info.clusterKey) ?? 0) + 1
        );
        degreeByCluster.set(
          targetInfo.clusterKey,
          (degreeByCluster.get(targetInfo.clusterKey) ?? 0) + 1
        );
      } else {
        const mesoKey = `${info.nodeId}->${targetInfo.nodeId}`;
        if (!mesoEdgeSet.has(mesoKey)) {
          mesoEdgeSet.add(mesoKey);
          mesoEdges.push({
            id: `pe-scan-${mesoEdges.length}`,
            layer: 2,
            clusterId: info.clusterKey,
            source: info.nodeId,
            target: targetInfo.nodeId,
            protocol: info.mesoProtocol || 'Import',
            throughput: 'static',
            color: SEMANTIC_COLORS[targetInfo.kind],
          });
        }
      }
    }
  }

  // Emit declared C# <ProjectReference> cross-project Macro edges when both clusters exist
  for (const proj of csProjects) {
    if (!clusterFiles.has(proj.name)) continue;
    for (const ref of proj.projectRefs ?? []) {
      const targetProj = csProjectByPathLower.get(ref.targetCsprojNorm.toLowerCase());
      if (!targetProj || !clusterFiles.has(targetProj.name) || targetProj.name === proj.name) {
        continue;
      }
      const edgeKey = `${proj.name}->${targetProj.name}`;
      if (!macroEdgeSet.has(edgeKey)) {
        macroEdgeSet.set(edgeKey, {
          id: `me-scan-${macroEdgeSet.size}`,
          layer: 1,
          source: proj.name,
          target: targetProj.name,
          protocol: 'C# ProjectRef',
          throughput: 'static',
          color: SEMANTIC_COLORS.contract,
        });
        degreeByCluster.set(proj.name, (degreeByCluster.get(proj.name) ?? 0) + 1);
        degreeByCluster.set(targetProj.name, (degreeByCluster.get(targetProj.name) ?? 0) + 1);
      }
    }
  }

  // Emit cross-language PS -> C# Macro edges for `dotnet run/build/test --project <path>`
  for (const info of allInfos) {
    if (info.language !== 'powershell') continue;
    for (const ref of info.meta?.rawDepRefs ?? []) {
      if (ref.kind !== 'dotnet-project') continue;
      const resolvedCsproj = toPosix(
        path.resolve(path.dirname(info.absPath), ref.spec.replace(/\\/g, path.sep))
      ).toLowerCase();
      const targetProj =
        csProjectByPathLower.get(resolvedCsproj) ??
        csProjects.find((p) => p.csprojPath.toLowerCase().endsWith(ref.spec.replace(/\\/g, '/').toLowerCase()));
      if (!targetProj || !clusterFiles.has(targetProj.name) || targetProj.name === info.clusterKey) {
        continue;
      }
      const edgeKey = `${info.clusterKey}->${targetProj.name}`;
      if (!macroEdgeSet.has(edgeKey)) {
        macroEdgeSet.set(edgeKey, {
          id: `me-scan-${macroEdgeSet.size}`,
          layer: 1,
          source: info.clusterKey,
          target: targetProj.name,
          protocol: 'CLI / dotnet',
          throughput: 'static',
          color: SEMANTIC_COLORS.agent_worker,
        });
        degreeByCluster.set(info.clusterKey, (degreeByCluster.get(info.clusterKey) ?? 0) + 1);
        degreeByCluster.set(targetProj.name, (degreeByCluster.get(targetProj.name) ?? 0) + 1);
      }
    }
  }

  // Emit declared Unreal .Build.cs cross-module Macro edges when clusters exist
  if (unrealModules.length > 0) {
    const clustersByMod = new Map();
    for (const cKey of clusterFiles.keys()) {
      for (const mod of unrealModules) {
        if (cKey === mod.name || cKey.startsWith(`${mod.name}-`)) {
          if (!clustersByMod.has(mod.name)) clustersByMod.set(mod.name, []);
          clustersByMod.get(mod.name).push(cKey);
        }
      }
    }
    for (const mod of unrealModules) {
      const srcAnchor =
        clusterFiles.has(mod.name)
          ? mod.name
          : clustersByMod.get(mod.name)?.[0];
      if (!srcAnchor) continue;
      for (const depName of mod.deps) {
        const dstAnchor =
          clusterFiles.has(depName)
            ? depName
            : clustersByMod.get(depName)?.[0];
        if (!dstAnchor || dstAnchor === srcAnchor) continue;
        // Skip if any #include macro edge already links srcMod -> dstMod
        const alreadyLinked = Array.from(macroEdgeSet.values()).some(
          (e) =>
            (e.source === mod.name || e.source.startsWith(`${mod.name}-`)) &&
            (e.target === depName || e.target.startsWith(`${depName}-`))
        );
        if (alreadyLinked) continue;
        const edgeKey = `${srcAnchor}->${dstAnchor}`;
        if (!macroEdgeSet.has(edgeKey)) {
          macroEdgeSet.set(edgeKey, {
            id: `me-scan-${macroEdgeSet.size}`,
            layer: 1,
            source: srcAnchor,
            target: dstAnchor,
            protocol: 'UE Build.cs',
            throughput: 'static',
            color: SEMANTIC_COLORS.contract,
          });
          degreeByCluster.set(srcAnchor, (degreeByCluster.get(srcAnchor) ?? 0) + 1);
          degreeByCluster.set(dstAnchor, (degreeByCluster.get(dstAnchor) ?? 0) + 1);
        }
      }
    }
  }

  // Tier 2: Universal language-agnostic structural graph anomalies
  const clusterKeysUnsorted = Array.from(clusterFiles.keys());
  const { anomaliesByNodeId, cycleMesoEdgeKeys, cycleMacroEdgeKeys } =
    detectGraphAnomalies({
      allInfos,
      fileEdges,
      clusters: clusterKeysUnsorted,
      csProjects,
      unrealModules,
    });

  // Tier 3: Optional opt-in host CLI tool diagnostics seam
  const hostDiagResult = options.hostTools
    ? collectHostToolDiagnostics(targetDir, parsedByPath, {
        hostTools: options.hostTools,
        ignoreDirs: IGNORE_DIRS_LOWER,
        existingPsErrorMap: psErrorMap,
        existingPyErrorMap: pyErrorMap,
      })
    : {
        diagnosticsByNorm: new Map(),
        summary: { enabled: false, toolsRun: [], toolsSkipped: [], totalAdded: 0 },
      };

  // Merge Tier 2 + Tier 3 diagnostics into infos and rebuild AST/snippet if needed
  for (const info of allInfos) {
    const anomalies = anomaliesByNodeId.get(info.nodeId) ?? [];
    const hostDiags =
      hostDiagResult.diagnosticsByNorm.get(info.norm.toLowerCase()) ?? [];
    if (anomalies.length === 0 && hostDiags.length === 0) continue;

    const merged = mergeDiagnostics(info.lintDiagnostics, [...hostDiags, ...anomalies], 12);
    info.lintDiagnostics = merged;

    let sliceStart = info.meta?.sliceStart ?? 0;
    const allLines = info.rawContent.split(/\r?\n/);
    const maxLineDiag = merged
      .filter((d) => d.rule !== 'size/large-module')
      .reduce((m, d) => Math.max(m, d.line || 0), 0);
    const currentSnippetLines = info.sourceCode.split('\n').length;
    if (maxLineDiag > sliceStart + currentSnippetLines) {
      const rebuilt = buildSnippet(
        allLines,
        info.meta?.snippetStartLine ?? sliceStart,
        Math.max(48, currentSnippetLines),
        merged
      );
      sliceStart = rebuilt.sliceStart;
      info.sourceCode = rebuilt.sourceCode || info.sourceCode;
      info.contractJson = {
        ...info.contractJson,
        snippetStartLine: sliceStart + 1,
      };
    }

    info.ast = buildAstGraph(
      info.fnName,
      info.absPath,
      info.meta?.astSteps ?? [],
      merged,
      sliceStart
    );
  }

  // Flag cycle edges for distinct visualization
  for (const edge of macroEdgeSet.values()) {
    if (cycleMacroEdgeKeys.has(`${edge.source}->${edge.target}`)) {
      edge.isCycle = true;
    }
  }
  for (const edge of mesoEdges) {
    if (cycleMesoEdgeKeys.has(`${edge.source}->${edge.target}`)) {
      edge.isCycle = true;
    }
  }

  // Layout Macro Clusters (highest-degree hub at center; tie-break by moduleCount then lineCount)
  const lineCountByCluster = new Map();
  for (const key of clusterKeysUnsorted) {
    const fileNorms = clusterFiles.get(key) ?? [];
    const total = fileNorms.reduce((s, n) => s + (parsedByPath.get(n)?.lineCount ?? 0), 0);
    lineCountByCluster.set(key, total);
  }
  const clusterKeys = clusterKeysUnsorted.sort(
    (a, b) =>
      (degreeByCluster.get(b) ?? 0) - (degreeByCluster.get(a) ?? 0) ||
      (clusterFiles.get(b)?.length ?? 0) - (clusterFiles.get(a)?.length ?? 0) ||
      (lineCountByCluster.get(b) ?? 0) - (lineCountByCluster.get(a) ?? 0) ||
      a.localeCompare(b)
  );
  const centerKey = clusterKeys[0];
  const outerKeys = clusterKeys.slice(1);
  const maxClusterLabel = clusterKeys.reduce(
    (m, k) => Math.max(m, prettyClusterName(k, isCodeSpaceSelf).length),
    0
  );
  const useTwoRings = clusterKeys.length > 24;
  const innerRingCount = useTwoRings ? Math.min(12, outerKeys.length) : outerKeys.length;
  const innerRadiusX = Number(
    Math.max(5.8, 5.2 + innerRingCount * 0.45 + (maxClusterLabel > 18 ? 0.6 : 0)).toFixed(2)
  );
  const innerRadiusZ = Number(Math.max(4.0, 3.6 + innerRingCount * 0.34).toFixed(2));
  const outerRingCount = Math.max(0, outerKeys.length - innerRingCount);
  const outerRadiusX = Number(
    Math.max(innerRadiusX + 5.8, innerRadiusX + 3.8 + outerRingCount * 0.22).toFixed(2)
  );
  const outerRadiusZ = Number(
    Math.max(innerRadiusZ + 4.4, innerRadiusZ + 3.0 + outerRingCount * 0.16).toFixed(2)
  );

  const clusters = clusterKeys.map((key, idx) => {
    const fileNorms = clusterFiles.get(key);
    const items = fileNorms.map((n) => parsedByPath.get(n));
    const lintCount = items.reduce((s, i) => s + i.lintDiagnostics.length, 0);
    const kindCounts = new Map();
    for (const i of items) {
      kindCounts.set(i.kind, (kindCounts.get(i.kind) ?? 0) + 1);
    }
    const dominantKind =
      Array.from(kindCounts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] ??
      'logic_core';

    let pos = [0, 0.2, 0.1];
    if (key !== centerKey) {
      const outerIdx = outerKeys.indexOf(key);
      if (useTwoRings && outerIdx >= innerRingCount) {
        const ringIdx = outerIdx - innerRingCount;
        const angle = (ringIdx / Math.max(1, outerRingCount)) * Math.PI * 2 - Math.PI * 0.5;
        pos = [
          Number((Math.cos(angle) * outerRadiusX).toFixed(2)),
          Number((ringIdx % 2 === 0 ? 0.75 : -0.75).toFixed(2)),
          Number((Math.sin(angle) * outerRadiusZ + 0.8).toFixed(2)),
        ];
      } else {
        const angle = (outerIdx / Math.max(1, innerRingCount)) * Math.PI * 2 - Math.PI * 0.65;
        pos = [
          Number((Math.cos(angle) * innerRadiusX).toFixed(2)),
          Number((outerIdx % 2 === 0 ? 0.55 : -0.65).toFixed(2)),
          Number((Math.sin(angle) * innerRadiusZ + 0.8).toFixed(2)),
        ];
      }
    }

    const totalLines = items.reduce((s, i) => s + i.lineCount, 0);
    const clusterHasError = items.some((i) =>
      i.lintDiagnostics.some((d) => d.severity === 'error')
    );
    const csProj = csProjectByCluster.get(key);
    const isTestCluster = Boolean(
      csProj?.isTestProject || /(?:tests?|specs?|unittests?|perftest|benchmark)/i.test(key)
    );
    return {
      id: key,
      name: prettyClusterName(key, isCodeSpaceSelf),
      tag: key.toUpperCase(),
      kind: dominantKind,
      visualArchetype: resolveClusterArchetype(
        key,
        dominantKind,
        key === centerKey,
        isTestCluster
      ),
      position: pos,
      color: SEMANTIC_COLORS[dominantKind],
      moduleCount: items.length,
      lineCount: totalLines,
      throughput: `${totalLines} LOC`,
      latencyMs: 0,
      contractCompliance: 100,
      status: clusterHasError ? 'failing' : lintCount > 0 ? 'warning' : 'healthy',
      lintCount,
      description: csProj
        ? `C# .csproj project (${csProj.projectRefs.length} ProjectRef(s)) containing ${items.length} module(s) and ${totalLines} total lines of code.`
        : `Scanned directory cluster containing ${items.length} module(s) and ${totalLines} total lines of code.`,
      subTags: items.slice(0, 3).map((i) => i.baseName.toUpperCase()),
    };
  });

  // Layout Meso Nodes per cluster ordered by architectural tier on widened grid
  const mesoNodes = [];
  for (const key of clusterKeys) {
    const items = clusterFiles
      .get(key)
      .map((n) => parsedByPath.get(n))
      .sort(
        (a, b) =>
          (MESO_TIER_ORDER[a.kind] ?? 2) - (MESO_TIER_ORDER[b.kind] ?? 2) ||
          a.baseName.localeCompare(b.baseName)
      );
    const maxNameLen = items.reduce(
      (m, i) => Math.max(m, i.baseName.replace(path.extname(i.baseName), '').length),
      0
    );
    let spaceX = maxNameLen >= 28 ? 5.6 : maxNameLen >= 20 ? 5.0 : 4.4;
    let spaceZ = maxNameLen >= 28 ? 4.4 : maxNameLen >= 20 ? 4.0 : 3.6;
    if (items.length >= 16) {
      spaceX = Math.max(spaceX, 5.2);
      spaceZ = Math.max(spaceZ, 4.2);
    }

    // Role-grouped spatial lanes for normal clusters (<= 60 files) with >= 2 architectural roles
    const distinctKinds = new Set(items.map((i) => i.kind));
    const useRoleLanes = items.length <= 60 && distinctKinds.size >= 2;
    const posByIndex = new Array(items.length);

    if (useRoleLanes) {
      const maxCols = Math.max(3, Math.min(6, Math.ceil(Math.sqrt(items.length))));
      const roleOrder = ['contract', 'data_model', 'logic_core', 'agent_worker'];
      let cursorZ = 0;
      const groups = roleOrder
        .map((kind) =>
          items
            .map((info, idx) => ({ info, idx }))
            .filter(({ info }) => info.kind === kind)
        )
        .filter((g) => g.length > 0);

      groups.forEach((group, gIdx) => {
        if (gIdx > 0) cursorZ += 2.2; // visible lane separation between distinct roles
        const groupRows = Math.ceil(group.length / maxCols);
        for (let r = 0; r < groupRows; r++) {
          const rowItems = group.slice(r * maxCols, (r + 1) * maxCols);
          rowItems.forEach(({ idx }, cIdx) => {
            const x = Number(((cIdx - (rowItems.length - 1) / 2) * spaceX).toFixed(2));
            posByIndex[idx] = [x, 0, cursorZ];
          });
          cursorZ += spaceZ;
        }
      });

      const minZ = Math.min(...posByIndex.map((p) => p[2]));
      const maxZ = Math.max(...posByIndex.map((p) => p[2]));
      const midZ = (minZ + maxZ) / 2;
      for (let i = 0; i < posByIndex.length; i++) {
        posByIndex[i][2] = Number((posByIndex[i][2] - midZ).toFixed(2));
      }
    } else {
      const cols = Math.max(1, Math.min(6, Math.ceil(Math.sqrt(items.length))));
      const rows = Math.ceil(items.length / cols);
      items.forEach((_, i) => {
        const col = i % cols;
        const row = Math.floor(i / cols);
        posByIndex[i] = [
          Number(((col - (cols - 1) / 2) * spaceX).toFixed(2)),
          0,
          Number(((row - (rows - 1) / 2) * spaceZ).toFixed(2)),
        ];
      });
    }

    const stemCounts = new Map();
    for (const item of items) {
      const stemLower = item.baseName
        .replace(path.extname(item.baseName), '')
        .toLowerCase();
      stemCounts.set(stemLower, (stemCounts.get(stemLower) ?? 0) + 1);
    }

    items.forEach((info, i) => {
      const [x, , z] = posByIndex[i];

      const stem = info.baseName.replace(path.extname(info.baseName), '');
      const keepExt =
        info.language === 'cpp' || (stemCounts.get(stem.toLowerCase()) ?? 0) > 1;
      const displayName = (keepExt ? info.baseName : stem).toUpperCase();

      const resolvedOutCount = outDegreeByNode.get(info.nodeId) ?? 0;
      const resolvedInCount = inDegreeByNode.get(info.nodeId) ?? 0;
      const nodeHasError = info.lintDiagnostics.some((d) => d.severity === 'error');
      const nodeHasAnomaly = info.lintDiagnostics.some(
        (d) => d.category === 'anomaly' || (typeof d.rule === 'string' && d.rule.startsWith('graph/'))
      );
      const compactSource = compactMode
        ? nodeHasError || nodeHasAnomaly
          ? info.sourceCode.split('\n').slice(0, 12).join('\n').slice(0, 420)
          : ''
        : info.sourceCode;
      const compactContractTs = compactMode
        ? info.interfaces.length > 0
          ? info.contractTs.slice(0, 200)
          : ''
        : info.contractTs;
      const compactAst =
        compactMode && !nodeHasError && !nodeHasAnomaly
          ? {
              functionName: info.fnName,
              entryNodeId: 'e',
              nodes: [
                {
                  id: 'e',
                  label: 'ENTRY',
                  detail: info.fnName.slice(0, 20),
                  astType: 'ENTRY',
                  position: [0, 0, 0],
                  codeLines: [1, 1],
                  status: 'healthy',
                  description: '',
                },
              ],
              edges: [],
            }
          : info.ast;
      const serializedDiagnostics = compactMode
        ? info.lintDiagnostics.slice(0, 4)
        : info.lintDiagnostics;
      const serializedContractJson = compactMode
        ? {
            language: info.language,
            lines: info.lineCount,
            exports: info.exportedNames.slice(0, 4),
            totalExportCount: info.exportedNames.length,
            importsCount: resolvedOutCount,
          }
        : {
            ...info.contractJson,
            totalExportCount: info.exportedNames.length,
            importsCount: resolvedOutCount,
          };
      const description = compactMode
        ? `${info.language} · ${info.lineCount}L · ${resolvedInCount} in / ${resolvedOutCount} out`
        : `Real scanned ${info.language} module (${info.lineCount} lines, ${info.exportedNames.length} export(s), ${resolvedOutCount} outgoing dep(s), ${resolvedInCount} incoming dep(s)).`;
      const preStripped = {
        codeSafe: stripCommentsForSeamScan(info.rawContent, info.language),
        sqlSafe: stripLineCommentsOnly(info.rawContent, info.language),
      };
      const externalIo = detectExternalIoSeams(info.rawContent, info.language, preStripped);
      const frontendSeam = detectFrontendSeams(
        info.rawContent,
        info.displayRel,
        info.language,
        preStripped
      );
      const dbSeam = detectDatabaseSeams(
        info.rawContent,
        info.displayRel,
        info.language,
        preStripped
      );
      const authSeam = detectAuthSeams(
        info.rawContent,
        info.displayRel,
        info.language,
        preStripped
      );
      const backendRoutes = detectBackendRoutes(
        info.rawContent,
        info.displayRel,
        info.language,
        preStripped
      );
      const eventBus = detectEventBusSeams(info.rawContent, info.language, preStripped);
      mesoNodes.push({
        id: info.nodeId,
        clusterId: info.clusterKey,
        name: info.baseName,
        displayName,
        kind: info.kind,
        position: [x, 0, z],
        status: nodeHasError
          ? 'failing'
          : info.lintDiagnostics.length > 0
            ? 'warning'
            : 'healthy',
        filePath: info.displayRel,
        lineCount: info.lineCount,
        description,
        metrics: {
          throughput: `${info.lineCount} LOC`,
          latencyMs: 0,
          contractCompliance: 100,
          testPass: 0,
          testFail: 0,
        },
        lintDiagnostics: serializedDiagnostics,
        contractTs: compactContractTs,
        contractJson: serializedContractJson,
        sourceCode: compactSource,
        ast: compactAst,
        ...(externalIo.length > 0 ? { externalIo } : {}),
        ...(frontendSeam ? { frontendSeam } : {}),
        ...(dbSeam ? { dbSeam } : {}),
        ...(authSeam ? { authSeam } : {}),
        ...(backendRoutes ? { backendRoutes } : {}),
        ...(eventBus ? { eventBus } : {}),
      });
    });
  }

  // Deduplicated cross-cluster & intra-cluster file-level dependency edges for MCP/graph queries
  const blueprintFileEdgesMap = new Map();
  for (const edge of fileEdges) {
    const key = `${edge.sourceNodeId}->${edge.targetNodeId}`;
    const existing = blueprintFileEdgesMap.get(key);
    const isCycle = cycleMesoEdgeKeys.has(key);
    if (!existing) {
      const entry = {
        source: edge.sourceNodeId,
        target: edge.targetNodeId,
        sourceClusterId: edge.sourceCluster,
        targetClusterId: edge.targetCluster,
      };
      if (edge.isLazy) entry.isLazy = true;
      if (isCycle) entry.isCycle = true;
      blueprintFileEdgesMap.set(key, entry);
    } else {
      if (existing.isLazy && !edge.isLazy) delete existing.isLazy;
      if (isCycle) existing.isCycle = true;
    }
  }
  const blueprintFileEdges = Array.from(blueprintFileEdgesMap.values());

  // In compact mode, cap intra-cluster mesoEdges per cluster at 800 (prioritizing cycles & error/anomaly nodes)
  let finalMesoEdges = mesoEdges;
  if (compactMode && mesoEdges.length > 800) {
    const flaggedNodeIds = new Set();
    for (const info of allInfos) {
      if (
        info.lintDiagnostics.some(
          (d) =>
            d.severity === 'error' ||
            d.category === 'anomaly' ||
            (typeof d.rule === 'string' && d.rule.startsWith('graph/'))
        )
      ) {
        flaggedNodeIds.add(info.nodeId);
      }
    }
    const byCluster = new Map();
    for (const e of mesoEdges) {
      let arr = byCluster.get(e.clusterId);
      if (!arr) {
        arr = [];
        byCluster.set(e.clusterId, arr);
      }
      arr.push(e);
    }
    const capped = [];
    for (const arr of byCluster.values()) {
      if (arr.length <= 800) {
        capped.push(...arr);
      } else {
        arr.sort((a, b) => {
          const ac = a.isCycle ? 2 : flaggedNodeIds.has(a.source) || flaggedNodeIds.has(a.target) ? 1 : 0;
          const bc = b.isCycle ? 2 : flaggedNodeIds.has(b.source) || flaggedNodeIds.has(b.target) ? 1 : 0;
          return bc - ac;
        });
        capped.push(...arr.slice(0, 800));
      }
    }
    finalMesoEdges = capped;
  }

  const macroEdges = Array.from(macroEdgeSet.values());

  // H1.8A: Full-stack HTTP wire bridges (Frontend apiEndpoints <-> Backend route handlers)
  const bridges = resolveFullStackBridges(mesoNodes);
  const existingMacroKeys = new Set(macroEdges.map((e) => `${e.source}->${e.target}`));
  for (const b of bridges) {
    const fileKey = `${b.sourceNodeId}->${b.targetNodeId}`;
    if (!blueprintFileEdgesMap.has(fileKey)) {
      blueprintFileEdgesMap.set(fileKey, {
        source: b.sourceNodeId,
        target: b.targetNodeId,
        sourceClusterId: b.sourceClusterId,
        targetClusterId: b.targetClusterId,
        isBridge: true,
      });
    } else {
      blueprintFileEdgesMap.get(fileKey).isBridge = true;
    }

    if (b.sourceClusterId !== b.targetClusterId) {
      const mKey = `${b.sourceClusterId}->${b.targetClusterId}`;
      if (!existingMacroKeys.has(mKey)) {
        existingMacroKeys.add(mKey);
        macroEdges.push({
          id: `me-bridge-${macroEdges.length}`,
          layer: 1,
          source: b.sourceClusterId,
          target: b.targetClusterId,
          protocol: 'HTTP Bridge',
          throughput: 'http',
          color: '#0ea5e9',
          isBridge: true,
        });
      } else {
        const existing = macroEdges.find(
          (e) => e.source === b.sourceClusterId && e.target === b.targetClusterId
        );
        if (existing) existing.isBridge = true;
      }
    } else if (!finalMesoEdges.some((e) => e.source === b.sourceNodeId && e.target === b.targetNodeId)) {
      finalMesoEdges.push({
        id: `m-bridge-${finalMesoEdges.length}`,
        layer: 2,
        clusterId: b.sourceClusterId,
        source: b.sourceNodeId,
        target: b.targetNodeId,
        protocol: 'HTTP Bridge',
        throughput: b.endpoint,
        color: '#0ea5e9',
        isBridge: true,
      });
    }
  }
  const mergedBlueprintFileEdges = Array.from(blueprintFileEdgesMap.values());

  // H1.8A: UML Lollipop & Socket interface wiring (implements / requiredBy)
  const rawContentByNodeId = new Map(
    allInfos.map((i) => [i.nodeId, { content: i.rawContent, language: i.language }])
  );
  const { wiringByNodeId, implementsEdgeKeys, interfaceSummary } = resolveInterfaceWiring(
    mesoNodes,
    mergedBlueprintFileEdges,
    finalMesoEdges,
    rawContentByNodeId,
    (fp, node) => isTestFilePath(fp) || (clusters.find((c) => c.id === node.clusterId)?.visualArchetype === 'risk_pipeline')
  );
  for (const node of mesoNodes) {
    const wiring = wiringByNodeId.get(node.id);
    if (wiring) {
      node.interfaceWiring = wiring;
    }
  }
  for (const fe of mergedBlueprintFileEdges) {
    if (implementsEdgeKeys.has(`${fe.source}->${fe.target}`)) {
      fe.isImplements = true;
    }
  }
  for (const me of finalMesoEdges) {
    if (implementsEdgeKeys.has(`${me.source}->${me.target}`)) {
      me.isImplements = true;
      me.protocol = 'Implements';
    }
  }

  const testClusterIds = new Set(
    clusters
      .filter((c) => c.visualArchetype === 'risk_pipeline')
      .map((c) => c.id)
  );
  const { coverageByNodeId, smellsByNodeId, summary: seamSummary } =
    computeSeamAndCoverageSummary(
      mesoNodes,
      mergedBlueprintFileEdges,
      finalMesoEdges,
      (fp, node) => isTestFilePath(fp) || testClusterIds.has(node.clusterId)
    );
  for (const node of mesoNodes) {
    const cov = coverageByNodeId.get(node.id);
    if (cov) {
      node.testCoverage = cov;
    }
    const nodeSmells = smellsByNodeId.get(node.id);
    if (nodeSmells && nodeSmells.length > 0) {
      node.archSmells = nodeSmells;
    }
  }
  if (bridges.length > 0) {
    seamSummary.bridges = bridges;
  }
  if (interfaceSummary.totalContracts > 0 || interfaceSummary.implementationLinks > 0) {
    seamSummary.interfaceSummary = interfaceSummary;
  }

  // H1.8B: Invisible Pub-Sub / Event Bus edges
  const { links: eventLinks, summary: eventsSummary } = resolveEventBusEdges(mesoNodes);
  const macroKeysWithEvents = new Set(macroEdges.map((e) => `${e.source}->${e.target}`));
  for (const ev of eventLinks) {
    const fKey = `${ev.sourceNodeId}->${ev.targetNodeId}`;
    if (!blueprintFileEdgesMap.has(fKey)) {
      blueprintFileEdgesMap.set(fKey, {
        source: ev.sourceNodeId,
        target: ev.targetNodeId,
        sourceClusterId: ev.sourceClusterId,
        targetClusterId: ev.targetClusterId,
        isEvent: true,
      });
    } else {
      blueprintFileEdgesMap.get(fKey).isEvent = true;
    }
    if (ev.sourceClusterId !== ev.targetClusterId) {
      const mKey = `${ev.sourceClusterId}->${ev.targetClusterId}`;
      if (!macroKeysWithEvents.has(mKey)) {
        macroKeysWithEvents.add(mKey);
        macroEdges.push({
          id: `me-event-${macroEdges.length}`,
          layer: 1,
          source: ev.sourceClusterId,
          target: ev.targetClusterId,
          protocol: 'Event Bus',
          throughput: ev.eventName,
          color: '#d946ef',
          isEvent: true,
        });
      } else {
        const existing = macroEdges.find(
          (e) => e.source === ev.sourceClusterId && e.target === ev.targetClusterId
        );
        if (existing) existing.isEvent = true;
      }
    } else if (!finalMesoEdges.some((e) => e.source === ev.sourceNodeId && e.target === ev.targetNodeId)) {
      finalMesoEdges.push({
        id: `m-event-${finalMesoEdges.length}`,
        layer: 2,
        clusterId: ev.sourceClusterId,
        source: ev.sourceNodeId,
        target: ev.targetNodeId,
        protocol: 'Event Bus',
        throughput: ev.eventName,
        color: '#d946ef',
        isEvent: true,
      });
    }
  }
  const finalBlueprintFileEdges = Array.from(blueprintFileEdgesMap.values());
  if (eventsSummary) {
    seamSummary.events = eventsSummary;
  }

  // H1.8B: Git Churn x Complexity Hotspots (90d)
  const churnMap = extractGitChurnMap(targetDir);
  const { hotspotsByNodeId, summary: hotspotsSummary } = computeChurnHotspots(
    mesoNodes,
    finalBlueprintFileEdges,
    churnMap,
    (fp, node) => isTestFilePath(fp) || testClusterIds.has(node.clusterId)
  );
  for (const node of mesoNodes) {
    const hs = hotspotsByNodeId.get(node.id);
    if (hs) node.churnHotspot = hs;
  }
  if (hotspotsSummary) {
    seamSummary.hotspots = hotspotsSummary;
  }

  const gitHistory = extractRealGitHistory(targetDir, clusters, mesoNodes);
  const liveDiff = extractLiveGitDiff(targetDir, mesoNodes, finalMesoEdges, finalBlueprintFileEdges);
  const unscannedByExt = Array.from(unscannedCounts.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([ext, count]) => ({ ext, count }));
  const totalSkippedFiles = unscannedByExt.reduce((sum, item) => sum + item.count, 0);

  return {
    schemaVersion: '2050.4',
    project: path.basename(targetDir).toUpperCase(),
    exportedAt: new Date().toISOString(),
    clusters,
    macroEdges,
    mesoNodes,
    mesoEdges: finalMesoEdges,
    ...(compactMode && !options.includeFileEdges ? {} : { fileEdges: finalBlueprintFileEdges }),
    gitHistory,
    liveDiff,
    seamSummary,
    ...(compactMode ? { compactMode: true } : {}),
    ...(totalSkippedFiles > 0
      ? {
          unscannedSummary: {
            totalSkippedFiles,
            byExtension: unscannedByExt,
          },
        }
      : {}),
    ...(hostDiagResult.summary.enabled ? { hostDiagnostics: hostDiagResult.summary } : {}),
  };
}

function main() {
  const args = process.argv.slice(2);
  const positional = [];
  let hostTools = false;
  let excludeTests = false;
  let dirFlag = '';

  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--host-tools') {
      hostTools = true;
    } else if (arg.startsWith('--host-tools=')) {
      const val = arg.slice('--host-tools='.length).trim();
      hostTools = val ? val.split(',').map((s) => s.trim()).filter(Boolean) : true;
    } else if (arg === '--no-tests') {
      excludeTests = true;
    } else if ((arg === '--dir' || arg === '--root') && args[i + 1]) {
      dirFlag = args[++i];
    } else if (!arg.startsWith('--')) {
      positional.push(arg);
    }
  }

  const targetDir = path.resolve(dirFlag || positional[0] || process.cwd());
  const outPath = path.resolve(
    (dirFlag ? positional[0] : positional[1]) ||
      path.join(process.cwd(), 'public', 'blueprints', 'codespace-self.json')
  );

  let blueprint;
  try {
    blueprint = scanRepository(targetDir, { hostTools, excludeTests });
  } catch (err) {
    console.error(err instanceof Error ? err.message : String(err));
    process.exit(1);
  }

  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, JSON.stringify(blueprint, null, 2), 'utf8');

  const toolNote = blueprint.hostDiagnostics
    ? ` [host-tools: ${blueprint.hostDiagnostics.toolsRun.join(',') || 'none'}, +${blueprint.hostDiagnostics.totalAdded}]`
    : '';
  console.log(
    `Scanned ${blueprint.project}: ${blueprint.clusters.length} clusters, ${blueprint.macroEdges.length} macro edges, ${blueprint.mesoNodes.length} modules, ${blueprint.mesoEdges.length} meso edges${toolNote} -> ${outPath}`
  );
}

const isDirectRun =
  Boolean(process.argv[1]) &&
  path.resolve(process.argv[1]).toLowerCase() ===
    path.resolve(fileURLToPath(import.meta.url)).toLowerCase();

if (isDirectRun) {
  main();
}
