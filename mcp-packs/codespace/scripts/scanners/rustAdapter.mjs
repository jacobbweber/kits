import fs from 'node:fs';
import path from 'node:path';
import {
  buildAstGraph,
  buildBaseLintDiagnostics,
  buildSnippet,
  findBalancedBracketError,
  toPosix,
} from './shared.mjs';

export const RUST_EXTS = new Set(['.rs']);

const CARGO_DEFAULT_IGNORE = new Set([
  '.git',
  'node_modules',
  'target',
  'dist',
  'build',
  'vendor',
  'third_party',
  'worktrees',
  '.worktrees',
]);

function parseCargoToml(content) {
  const lines = content.split(/\r?\n/);
  let section = '';
  let name = '';
  const deps = [];

  for (const raw of lines) {
    const line = raw.split('#')[0].trim();
    if (!line) continue;
    const secMatch = line.match(/^\[([^\]]+)\]$/);
    if (secMatch) {
      section = secMatch[1].trim().toLowerCase();
      continue;
    }
    if (section === 'package' && !name) {
      const m = line.match(/^name\s*=\s*["']([^"']+)["']/);
      if (m) name = m[1].trim();
    } else if (
      section === 'dependencies' ||
      section === 'dev-dependencies' ||
      section === 'workspace.dependencies' ||
      section.endsWith('.dependencies')
    ) {
      const m = line.match(/^([A-Za-z0-9_-]+)\s*=/);
      if (m) deps.push(m[1].trim());
    }
  }
  return { name, deps };
}

export function discoverRustCrates(targetDir, ignoreDirs = CARGO_DEFAULT_IGNORE) {
  const crates = [];
  const lowerIgnores = new Set(Array.from(ignoreDirs, (d) => String(d).toLowerCase()));

  function walk(dir) {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (lowerIgnores.has(entry.name.toLowerCase())) continue;
        walk(full);
      } else if (entry.isFile() && entry.name === 'Cargo.toml') {
        try {
          const content = fs.readFileSync(full, 'utf8');
          const { name, deps } = parseCargoToml(content);
          if (!name) continue;
          const dirNorm = toPosix(path.resolve(dir));
          crates.push({
            name,
            identName: name.replace(/-/g, '_').toLowerCase(),
            cargoPath: toPosix(path.resolve(full)),
            dirNorm,
            dirNormLower: dirNorm.toLowerCase(),
            deps,
          });
        } catch {
          // Ignore unreadable Cargo.toml
        }
      }
    }
  }

  walk(targetDir);
  crates.sort((a, b) => b.dirNorm.length - a.dirNorm.length);
  return crates;
}

export function matchRustCrate(absPath, rustCrates) {
  if (!rustCrates || rustCrates.length === 0) return null;
  const dirLower = toPosix(path.dirname(path.resolve(absPath))).toLowerCase();
  for (const crate of rustCrates) {
    if (dirLower === crate.dirNormLower || dirLower.startsWith(`${crate.dirNormLower}/`)) {
      return crate;
    }
  }
  return null;
}

function collectRustBraceMembers(lines, startIdx) {
  const members = [];
  let depth = 0;
  let seenOpen = false;
  for (let i = startIdx; i < Math.min(lines.length, startIdx + 36); i++) {
    const line = lines[i];
    for (const ch of line) {
      if (ch === '{') {
        depth++;
        seenOpen = true;
      } else if (ch === '}') {
        depth--;
      }
    }
    if (i > startIdx && seenOpen && depth === 1) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('#[')) continue;
      const fnM = trimmed.match(/^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)/);
      if (fnM && members.length < 6) {
        members.push(fnM[1]);
        continue;
      }
      const fieldM = trimmed.match(/^(?:pub(?:\([^)]*\))?\s+)?([A-Za-z_]\w*)\s*:/);
      if (fieldM && members.length < 6) {
        members.push(fieldM[1]);
      }
    }
    if (seenOpen && depth <= 0) break;
  }
  return members;
}

export function classifyRustKind(relPosix, extracted) {
  const lower = toPosix(relPosix).toLowerCase();
  const types = extracted.meta?.types ?? [];
  const hasTrait = types.some((t) => t.kind === 'trait');
  if (
    /(?:^|\/)(?:types|schema|schemas|protocol|rpc|traits|contracts)(?:\/|\.rs$)/.test(lower) ||
    (hasTrait && extracted.fnCount === 0)
  ) {
    return 'contract';
  }
  if (
    /(?:^|\/)(?:models|model|state|store|data|config|entity|entities)(?:\/|\.rs$)/.test(lower) ||
    (types.length > 0 && extracted.fnCount === 0)
  ) {
    return 'data_model';
  }
  if (
    /(?:^|\/)(?:agent|agents|worker|workers|runtime|daemon|channels|gateway|orchestrator)(?:\/|\.rs$)/.test(
      lower
    )
  ) {
    return 'agent_worker';
  }
  return 'logic_core';
}

function expandRustUseTree(rawTree) {
  const cleaned = rawTree.replace(/\s+/g, ' ').trim().replace(/;$/, '');
  const results = [];
  const braceIdx = cleaned.indexOf('{');
  if (braceIdx === -1) {
    const seg = cleaned.split(/\s+as\s+/)[0].trim();
    if (seg && seg !== '*') results.push(seg);
    return results;
  }
  const prefix = cleaned.slice(0, braceIdx).replace(/::\s*$/, '');
  const closeIdx = cleaned.lastIndexOf('}');
  const inner = closeIdx > braceIdx ? cleaned.slice(braceIdx + 1, closeIdx) : cleaned.slice(braceIdx + 1);
  let depth = 0;
  let current = '';
  const parts = [];
  for (const ch of inner) {
    if (ch === '{') depth++;
    else if (ch === '}') depth--;
    if (ch === ',' && depth === 0) {
      parts.push(current.trim());
      current = '';
    } else {
      current += ch;
    }
  }
  if (current.trim()) parts.push(current.trim());
  for (const p of parts) {
    if (!p || p === '*' || p === 'self') {
      if (prefix) results.push(prefix);
      continue;
    }
    if (p.includes('{')) {
      for (const nested of expandRustUseTree(`${prefix}::${p}`)) results.push(nested);
    } else {
      const clean = p.split(/\s+as\s+/)[0].trim();
      if (clean && clean !== '*') results.push(prefix ? `${prefix}::${clean}` : clean);
    }
  }
  return results;
}

export function extractRustModule(absPath, content) {
  const allLines = content.split(/\r?\n/);
  const imports = [];
  const modDecls = [];
  const usePaths = [];
  const exportedNames = [];
  const interfaces = [];
  const types = [];
  const functions = [];
  let inBlockComment = false;
  let pendingUse = null;

  const pushExport = (name) => {
    if (name && !exportedNames.includes(name)) exportedNames.push(name);
  };

  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx];
    const trimmed = line.trim();
    if (!trimmed) continue;

    if (inBlockComment) {
      if (trimmed.includes('*/')) inBlockComment = false;
      continue;
    }
    if (trimmed.startsWith('/*')) {
      if (!trimmed.includes('*/')) inBlockComment = true;
      continue;
    }
    if (trimmed.startsWith('//')) continue;

    // Continue multi-line `use ...;`
    if (pendingUse !== null) {
      pendingUse.text += ' ' + trimmed;
      if (trimmed.includes(';')) {
        const expanded = expandRustUseTree(pendingUse.text);
        for (const p of expanded) {
          imports.push(p);
          usePaths.push({ path: p, line: pendingUse.line });
        }
        pendingUse = null;
      }
      continue;
    }

    // `mod foo;` / `pub mod foo;` (skip inline `mod tests {`)
    const modMatch = trimmed.match(/^(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_]\w*)\s*;/);
    if (modMatch) {
      const name = modMatch[1];
      imports.push(`mod:${name}`);
      modDecls.push({ name, line: idx + 1 });
      continue;
    }

    // `use ...;` / `pub use ...;`
    const useMatch = trimmed.match(/^(?:pub(?:\([^)]*\))?\s+)?use\s+(.+)$/);
    if (useMatch) {
      const rest = useMatch[1];
      if (rest.includes(';')) {
        const expanded = expandRustUseTree(rest.split(';')[0]);
        for (const p of expanded) {
          imports.push(p);
          usePaths.push({ path: p, line: idx + 1 });
        }
      } else {
        pendingUse = { text: rest, line: idx + 1 };
      }
      continue;
    }

    // `pub struct|enum|trait|type|const`
    const typeMatch = trimmed.match(
      /^(pub(?:\([^)]*\))?\s+)?(struct|enum|trait|type)\s+([A-Za-z_]\w*)/
    );
    if (typeMatch) {
      const isPub = Boolean(typeMatch[1]);
      const kind = typeMatch[2];
      const name = typeMatch[3];
      const members =
        kind === 'type' ? [] : collectRustBraceMembers(allLines, idx);
      types.push({ kind, name, line: idx, members, isPub });
      if (isPub) {
        pushExport(name);
        if (interfaces.length < 3) {
          interfaces.push({
            name,
            snippet: allLines.slice(idx, Math.min(allLines.length, idx + 10)).join('\n').slice(0, 320),
            members,
          });
        }
      }
      continue;
    }

    const constMatch = trimmed.match(/^pub(?:\([^)]*\))?\s+(?:const|static)\s+([A-Za-z_]\w*)/);
    if (constMatch) {
      pushExport(constMatch[1]);
      continue;
    }

    // `pub [async] fn name`
    const fnMatch = trimmed.match(
      /^(pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+([A-Za-z_]\w*)\s*[(<]/
    );
    if (fnMatch) {
      const isPub = Boolean(fnMatch[1]);
      const name = fnMatch[2];
      functions.push({ name, line: idx, isPub });
      if (isPub) pushExport(name);
    }
  }

  const focalFn =
    functions.find((f) => f.isPub) ??
    functions[0] ??
    null;

  const lintDiagnostics = [
    ...findBalancedBracketError(allLines, absPath, 'rust/syntax-error', 'rust'),
    ...buildBaseLintDiagnostics(
      allLines,
      absPath,
      [
        {
          idPrefix: 'lint-rs-unsafe',
          rule: 'rust/unsafe-block',
          regex: /\bunsafe\s*\{/,
          message: 'Unsafe Rust block bypasses borrow-checker memory safety guarantees.',
        },
        {
          idPrefix: 'lint-rs-panic',
          rule: 'rust/panic-macro',
          regex: /\b(?:panic|unimplemented|todo)!\s*\(/,
          message: 'Panic/todo macro will abort execution at runtime if reached.',
        },
      ],
      'slash'
    ),
  ];

  const snippetStartLine = focalFn
    ? focalFn.line
    : types[0]
      ? types[0].line
      : 0;
  const { snippetLines, sliceStart, sourceCode } = buildSnippet(
    allLines,
    snippetStartLine,
    48,
    lintDiagnostics
  );

  const fnName =
    focalFn?.name ??
    types[0]?.name ??
    path.basename(absPath, path.extname(absPath));

  const astSteps = [];
  for (let i = 0; i < snippetLines.length && astSteps.length < 4; i++) {
    const trimmed = snippetLines[i].trim();
    if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('/*') || trimmed.startsWith('*')) {
      continue;
    }
    const localLine = i + 1;
    if (/^(?:if|match)\s+/.test(trimmed)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: trimmed.replace(/\{$/, '').trim().slice(0, 22),
        line: localLine,
        description: 'Conditional branch or match expression in Rust function.',
      });
    } else if (/\.(?:iter|into_iter|map|filter|collect)\s*\(/.test(trimmed) || /^for\s+/.test(trimmed)) {
      astSteps.push({
        astType: 'MAP',
        label: 'MAP',
        detail: trimmed.slice(0, 22),
        line: localLine,
        description: 'Iterator transform or loop in Rust.',
      });
    } else if (/^return\b/.test(trimmed)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: trimmed.replace(/;$/, '').slice(0, 22),
        line: localLine,
        description: 'Explicit return from Rust function.',
      });
    } else if (/\.await\b/.test(trimmed)) {
      const callM = trimmed.match(/([A-Za-z_]\w*(?:::|\.)[A-Za-z_]\w*)\s*\(/);
      astSteps.push({
        astType: 'VERIFY',
        label: 'CALL',
        detail: `(${callM ? callM[1] : 'await'})`.slice(0, 22),
        line: localLine,
        description: 'Async call awaited in Rust flow.',
      });
    }
  }

  const contractTs =
    interfaces.length > 0
      ? interfaces.slice(0, 2).map((i) => i.snippet).join('\n\n')
      : `// Exported Rust symbols from ${path.basename(absPath)}\n${exportedNames.slice(0, 8).map((n) => `// pub ${n}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'rust',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'rust',
    imports,
    exportedNames,
    interfaces,
    fnCount: functions.length,
    typeOnlyCount: types.filter((t) => t.kind === 'trait' || t.kind === 'enum').length,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '// Empty Rust module',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'Rust use',
    mesoProtocol: 'use / mod',
    meta: {
      modDecls,
      usePaths,
      types,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function buildRustIndex(knownFilesSet, rustCrates = []) {
  const knownLowerMap = new Map();
  for (const norm of knownFilesSet) {
    knownLowerMap.set(norm.toLowerCase(), norm);
  }
  const crateByIdent = new Map();
  for (const c of rustCrates) {
    crateByIdent.set(c.identName, c);
  }
  return { knownLowerMap, rustCrates, crateByIdent };
}

function findRustModuleFile(knownLowerMap, baseDir, segs) {
  if (!segs || segs.length === 0) return null;
  for (let len = segs.length; len >= 1; len--) {
    const sub = segs.slice(0, len);
    const rsPath = toPosix(path.resolve(baseDir, ...sub) + '.rs').toLowerCase();
    const hitRs = knownLowerMap.get(rsPath);
    if (hitRs) return hitRs;
    const modPath = toPosix(path.resolve(baseDir, ...sub, 'mod.rs')).toLowerCase();
    const hitMod = knownLowerMap.get(modPath);
    if (hitMod) return hitMod;
  }
  return null;
}

export function resolveRustImports(info, rustIndex) {
  const { knownLowerMap, rustCrates, crateByIdent } = rustIndex;
  const targetMap = new Map(); // norm -> isLazy (eager false wins over lazy true)
  const unresolvedRelative = [];
  const fileDir = path.dirname(info.absPath);
  const fileStem = path.basename(info.absPath, '.rs');
  const owningCrate = matchRustCrate(info.absPath, rustCrates);
  const crateSrcDir = owningCrate
    ? path.join(owningCrate.dirNorm.replace(/\//g, path.sep), 'src')
    : null;

  const add = (norm, isLazy = false) => {
    if (!norm || norm === info.norm) return;
    if (!targetMap.has(norm) || !isLazy) {
      targetMap.set(norm, isLazy);
    }
  };

  // 1. `mod foo;` declarations
  for (const decl of info.meta?.modDecls ?? []) {
    const isRootMod = fileStem === 'mod' || fileStem === 'lib' || fileStem === 'main';
    const candidates = isRootMod
      ? [
          path.join(fileDir, `${decl.name}.rs`),
          path.join(fileDir, decl.name, 'mod.rs'),
        ]
      : [
          path.join(fileDir, fileStem, `${decl.name}.rs`),
          path.join(fileDir, fileStem, decl.name, 'mod.rs'),
          path.join(fileDir, `${decl.name}.rs`),
          path.join(fileDir, decl.name, 'mod.rs'),
        ];
    let hit = null;
    for (const c of candidates) {
      const m = knownLowerMap.get(toPosix(path.resolve(c)).toLowerCase());
      if (m) {
        hit = m;
        break;
      }
    }
    if (hit) {
      // `mod foo;` declares module tree ownership, not a runtime circular dependency.
      add(hit, true);
    }
  }

  // 2. `use ...;` paths
  for (const ref of info.meta?.usePaths ?? []) {
    const segs = ref.path.split('::').filter(Boolean);
    if (segs.length === 0) continue;
    const head = segs[0];
    const rest = segs.slice(1);

    if (head === 'crate' && crateSrcDir) {
      const hit = findRustModuleFile(knownLowerMap, crateSrcDir, rest);
      if (hit) add(hit);
    } else if (head === 'self') {
      const baseDir =
        fileStem === 'mod' || fileStem === 'lib' || fileStem === 'main'
          ? fileDir
          : path.join(fileDir, fileStem);
      const hit = findRustModuleFile(knownLowerMap, baseDir, rest);
      if (hit) add(hit);
    } else if (head === 'super') {
      const baseDir =
        fileStem === 'mod' || fileStem === 'lib' || fileStem === 'main'
          ? path.dirname(fileDir)
          : fileDir;
      const hit = findRustModuleFile(knownLowerMap, baseDir, rest);
      if (hit) add(hit);
    } else {
      const targetCrate = crateByIdent.get(head.toLowerCase());
      if (targetCrate) {
        const tSrc = path.join(targetCrate.dirNorm.replace(/\//g, path.sep), 'src');
        const hit =
          (rest.length > 0 ? findRustModuleFile(knownLowerMap, tSrc, rest) : null) ??
          knownLowerMap.get(toPosix(path.resolve(tSrc, 'lib.rs')).toLowerCase()) ??
          knownLowerMap.get(toPosix(path.resolve(tSrc, 'main.rs')).toLowerCase());
        if (hit) add(hit);
      }
    }
  }

  return {
    targets: Array.from(targetMap.entries()).map(([norm, isLazy]) => ({ norm, isLazy })),
    unresolvedRelative,
  };
}
