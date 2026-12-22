import fs from 'node:fs';
import path from 'node:path';
import {
  buildAstGraph,
  buildBaseLintDiagnostics,
  buildSnippet,
  findBalancedBracketError,
  toPosix,
} from './shared.mjs';

export const CPP_EXTS = new Set(['.h', '.hpp', '.hh', '.cpp', '.cc', '.cxx', '.inl']);
const GENERATED_CPP_RE = /\.(generated\.h|gen\.cpp|g\.cpp)$/i;

export function isGeneratedCppFile(fileName) {
  return GENERATED_CPP_RE.test(fileName);
}

function collectCppBraceMembers(lines, declLineIdx) {
  const members = [];
  let started = false;
  let depth = 0;

  for (let i = declLineIdx; i < Math.min(lines.length, declLineIdx + 55); i++) {
    const line = lines[i];
    if (!started) {
      if (line.includes('{')) {
        started = true;
        depth += (line.match(/\{/g) || []).length;
        depth -= (line.match(/\}/g) || []).length;
      } else if (line.includes(';')) {
        break; // forward declaration
      }
      continue;
    }

    if (depth === 1) {
      const trimmed = line.trim();
      if (
        trimmed &&
        !trimmed.startsWith('//') &&
        !trimmed.startsWith('/*') &&
        !trimmed.startsWith('*') &&
        !trimmed.startsWith('#') &&
        !/^(?:public|private|protected)\s*:/.test(trimmed) &&
        !/^(?:UPROPERTY|UFUNCTION|GENERATED_BODY|GENERATED_USTRUCT_BODY)\b/.test(trimmed)
      ) {
        const m = trimmed.match(
          /^(?:(?:virtual|static|inline|constexpr|explicit|const|mutable|friend|extern)\s+)*[\w:<>,*&\s]+?\s+([A-Za-z_]\w*)\s*(?:\(|=|;|\[|\{)/
        );
        if (
          m &&
          ![
            'if',
            'for',
            'while',
            'switch',
            'return',
            'new',
            'delete',
            'using',
            'typedef',
            'class',
            'struct',
            'enum',
            'override',
            'final',
          ].includes(m[1]) &&
          members.length < 6 &&
          !members.includes(m[1])
        ) {
          members.push(m[1]);
        }
      }
    }

    depth += (line.match(/\{/g) || []).length;
    depth -= (line.match(/\}/g) || []).length;
    if (depth <= 0) break;
  }

  return members;
}

export function discoverUnrealModules(rootDir, ignoreDirs = new Set()) {
  const modules = [];
  const lowerIgnores = new Set(Array.from(ignoreDirs, (d) => String(d).toLowerCase()));

  function visit(dir) {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (entry.isDirectory()) {
        if (!lowerIgnores.has(entry.name.toLowerCase())) {
          visit(path.join(dir, entry.name));
        }
        continue;
      }
      if (!entry.name.toLowerCase().endsWith('.build.cs')) continue;

      const buildCsAbs = path.resolve(dir, entry.name);
      let src = '';
      try {
        src = fs.readFileSync(buildCsAbs, 'utf8');
      } catch {
        continue;
      }
      const name = entry.name.replace(/\.build\.cs$/i, '');
      const dirNorm = toPosix(path.dirname(buildCsAbs));
      const buildCsPath = toPosix(buildCsAbs);
      const deps = new Set();

      const addRangeRe =
        /(?:Public|Private)DependencyModuleNames\.AddRange\s*\(\s*new\s+string\s*\[\s*\]\s*\{([\s\S]*?)\}/gi;
      let m;
      while ((m = addRangeRe.exec(src)) !== null) {
        const quotedRe = /"([^"]+)"/g;
        let q;
        while ((q = quotedRe.exec(m[1])) !== null) {
          deps.add(q[1].trim());
        }
      }
      const addSingleRe =
        /(?:Public|Private)DependencyModuleNames\.Add\s*\(\s*"([^"]+)"\s*\)/gi;
      while ((m = addSingleRe.exec(src)) !== null) {
        deps.add(m[1].trim());
      }

      modules.push({
        name,
        dirNorm,
        buildCsPath,
        isTestModule: /tests?$/i.test(name),
        deps: Array.from(deps),
      });
    }
  }

  visit(rootDir);
  return modules.sort((a, b) => b.dirNorm.length - a.dirNorm.length);
}

export function classifyCppKind(relPosix, extracted) {
  const lower = toPosix(relPosix).toLowerCase();
  const types = extracted.meta?.types ?? [];
  const hasInterface = types.some((t) => t.kind === 'interface');
  const onlyDataTypes =
    types.length > 0 && types.every((t) => t.kind === 'struct' || t.kind === 'enum');

  if (
    lower.includes('/interfaces/') ||
    lower.includes('/contracts/') ||
    hasInterface
  ) {
    return 'contract';
  }
  if (
    lower.includes('/data/') ||
    lower.includes('/models/') ||
    lower.includes('/types/') ||
    lower.includes('/tuning/') ||
    lower.includes('dataasset') ||
    onlyDataTypes
  ) {
    return 'data_model';
  }
  if (
    lower.includes('commandlet') ||
    lower.includes('worker') ||
    lower.includes('agent') ||
    lower.includes('subsystem') ||
    lower.includes('coordinator')
  ) {
    return 'agent_worker';
  }
  return 'logic_core';
}

const CONTROL_WORDS = new Set([
  'if',
  'else',
  'for',
  'while',
  'switch',
  'catch',
  'return',
  'sizeof',
  'decltype',
  'alignas',
  'new',
  'delete',
]);

export function extractCppModule(absPath, content) {
  const allLines = content.split(/\r?\n/);
  const isHeader = /\.(?:h|hpp|hh|hxx|inl)$/i.test(absPath);
  const imports = [];
  const includeRefs = [];
  const types = [];
  const exportedNames = [];
  const interfaces = [];
  const methods = [];

  let inBlockComment = false;
  let pendingUeMacro = '';

  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx];
    const trimmed = line.trim();

    if (inBlockComment) {
      if (trimmed.includes('*/')) inBlockComment = false;
      continue;
    }
    if (trimmed.startsWith('/*')) {
      if (!trimmed.includes('*/')) inBlockComment = true;
      continue;
    }
    if (!trimmed || trimmed.startsWith('//')) continue;

    // #include "local/header.h" or <RepoFolder/header.h> (skips *.generated.h; unresolved <system> headers stay silent)
    const incMatch = trimmed.match(/^#\s*include\s+(["<])([^">]+)[">]/);
    if (incMatch) {
      const isAngle = incMatch[1] === '<';
      const spec = incMatch[2].trim();
      if (!/\.generated\.h$/i.test(spec)) {
        imports.push(spec);
        includeRefs.push({
          spec,
          line: idx + 1,
          isDotRelative: !isAngle && spec.startsWith('.'),
          isAngle,
        });
      }
      continue;
    }

    // Track Unreal reflection macros to tag contracts/data types cleanly
    const ueMacro = trimmed.match(/^(UCLASS|USTRUCT|UENUM|UINTERFACE)\s*\(/);
    if (ueMacro) {
      pendingUeMacro = ueMacro[1];
      continue;
    }
    if (/^(?:GENERATED_BODY|GENERATED_USTRUCT_BODY)\s*\(/.test(trimmed)) {
      continue;
    }

    // Unreal module / automation test / log registration macros
    const ueReg = trimmed.match(
      /^(IMPLEMENT_PRIMARY_GAME_MODULE|IMPLEMENT_MODULE|IMPLEMENT_SIMPLE_AUTOMATION_TEST|IMPLEMENT_COMPLEX_AUTOMATION_TEST|DEFINE_LOG_CATEGORY)\s*\(\s*([^,)]+)/
    );
    if (ueReg) {
      const macroTarget = ueReg[2].trim();
      if (macroTarget && !exportedNames.includes(macroTarget)) {
        exportedNames.push(macroTarget);
      }
      if (ueReg[1].includes('AUTOMATION_TEST')) {
        methods.push({ name: macroTarget, line: idx, isCtor: false });
      }
      continue;
    }

    // class / struct / enum [class] declarations (skip API/DLL export macros like JPH_EXPORT, FOO_API, __declspec(...))
    const typeMatch = trimmed.match(
      /^(class|struct|enum(?:\s+class)?)\s+(?:(?:__declspec\([^)]*\)|alignas\([^)]*\)|[A-Z0-9_]+_(?:API|EXPORT|DLL|DECL)|API|EXPORT)\s+)*([A-Za-z_]\w*)(?:\s+final)?(?:\s*:\s*([^{;]+))?([;{])?/
    );
    if (typeMatch) {
      const rawKind = typeMatch[1].startsWith('enum') ? 'enum' : typeMatch[1];
      const name = typeMatch[2];
      const bases = typeMatch[3] ? typeMatch[3].trim() : '';
      const trailing = typeMatch[4] ?? '';
      const nextTrim = (allLines[idx + 1] ?? '').trim();
      const isForwardDecl = trailing === ';' && !line.includes('{') && !nextTrim.startsWith('{');
      if (!isForwardDecl) {
        const members = collectCppBraceMembers(allLines, idx);
        const kind =
          pendingUeMacro === 'UINTERFACE' || (rawKind === 'class' && bases.includes('IInterface'))
            ? 'interface'
            : rawKind;
        types.push({ kind, name, bases, line: idx, members });
        if (!exportedNames.includes(name)) exportedNames.push(name);
        interfaces.push({
          name,
          snippet: allLines.slice(idx, Math.min(allLines.length, idx + 14)).join('\n').slice(0, 420),
          members,
        });
      }
      pendingUeMacro = '';
      continue;
    }

    pendingUeMacro = '';

    // Out-of-line C++ method definition at top level (no leading whitespace):
    // ReturnType ClassName::MethodName(
    const oolMatch = !/^\s/.test(line)
      ? trimmed.match(
          /^(?:(?:static|inline|virtual|constexpr|const|unsigned|signed)\s+)*[\w:<>,*&\s]*?\b([A-Za-z_]\w*::(~?[A-Za-z_]\w*))\s*\(/
        )
      : null;
    if (
      oolMatch &&
      !trimmed.endsWith(';') &&
      !trimmed.startsWith('return ') &&
      !oolMatch[2].startsWith('~') &&
      !CONTROL_WORDS.has(oolMatch[2])
    ) {
      const classAndMethod = oolMatch[1];
      const [cls, meth] = classAndMethod.split('::');
      const isCtor = cls === meth;
      methods.push({ name: meth, fullName: classAndMethod, line: idx, isCtor });
      if (!isCtor && !exportedNames.includes(meth) && exportedNames.length < 24) {
        exportedNames.push(meth);
      }
      continue;
    }

    // Free function definition at top level, or prototype ending in ';' inside headers (no leading whitespace)
    if (
      !/^\s/.test(line) &&
      !trimmed.startsWith('#') &&
      !/^(?:return|delete|throw|using|typedef|friend)\b/.test(trimmed)
    ) {
      const parenIdx = trimmed.indexOf('(');
      if (parenIdx > 0 && !trimmed.slice(0, parenIdx).includes('=')) {
        const isTrailingSemi = trimmed.endsWith(';');
        if (isHeader || !isTrailingSemi) {
          const freeFn = trimmed.match(
            /^(?:(?:static|inline|constexpr|extern|virtual|friend|JPH_EXPORT|__declspec\([^)]*\))\s+)*[\w:<>,*&\s]+?\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:const|noexcept|override|final)?\s*(?:\{|;)?$/
          );
          if (
            freeFn &&
            !CONTROL_WORDS.has(freeFn[1]) &&
            !/^[A-Z0-9_]+$/.test(freeFn[1])
          ) {
            methods.push({ name: freeFn[1], line: idx, isCtor: false });
            if (!exportedNames.includes(freeFn[1]) && exportedNames.length < 24) {
              exportedNames.push(freeFn[1]);
            }
          }
        }
      }
    }
  }

  const focalMethod =
    methods.find((m) => !m.isCtor) ??
    methods[0] ??
    null;

  const lintDiagnostics = [
    ...findBalancedBracketError(allLines, absPath, 'cpp/syntax-error', 'cpp'),
    ...buildBaseLintDiagnostics(
      allLines,
      absPath,
      [
        {
          idPrefix: 'lint-cpp-goto',
          rule: 'cpp/raw-goto',
          regex: /\bgoto\s+[A-Za-z_]/,
          codeOnly: true,
          message: 'Avoid goto; prefer structured control flow or early returns.',
        },
        {
          idPrefix: 'lint-cpp-catch',
          rule: 'cpp/empty-catch',
          regex: /catch\s*\([^)]*\)\s*\{\s*\}/,
          codeOnly: true,
          message: 'Empty catch block silently swallows exceptions.',
        },
      ],
      'slash'
    ),
  ];

  const snippetStartLine = focalMethod
    ? focalMethod.line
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
    focalMethod?.name ??
    types[0]?.name ??
    path.basename(absPath, path.extname(absPath));

  const astSteps = [];
  for (let i = 0; i < snippetLines.length && astSteps.length < 4; i++) {
    const trimmed = snippetLines[i].trim();
    if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('/*') || trimmed.startsWith('*')) {
      continue;
    }
    const localLine = i + 1;
    if (/^(?:if|else\s+if)\s*\((.+)\)/.test(trimmed)) {
      const cond = trimmed.match(/^(?:if|else\s+if)\s*\((.+)\)/)?.[1] ?? trimmed;
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: `(${cond.replace(/\s+/g, ' ')})`,
        line: localLine,
        description: 'Conditional branch discovered in C++ function.',
      });
    } else if (/^switch\b/.test(trimmed)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: trimmed.replace(/\s+/g, ' '),
        line: localLine,
        description: 'Switch dispatch branch discovered in C++ function.',
      });
    } else if (/^(?:for|while)\s*\(/.test(trimmed)) {
      astSteps.push({
        astType: 'MAP',
        label: 'MAP',
        detail: trimmed.replace(/\s+/g, ' ').slice(0, 22),
        line: localLine,
        description: 'Loop iteration discovered in C++ function.',
      });
    } else if (/^return\b/.test(trimmed)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: trimmed.replace(/;$/, '').replace(/\s+/g, ' '),
        line: localLine,
        description: 'Returns from C++ function execution.',
      });
    } else if (i > 0 && (trimmed.includes('::') || trimmed.includes('->')) && /\w+\s*\(/.test(trimmed)) {
      const callMatch = trimmed.match(/([A-Za-z_]\w*(?:::|->)[A-Za-z_]\w*)\s*\(/);
      if (callMatch) {
        astSteps.push({
          astType: 'VERIFY',
          label: 'CALL',
          detail: `(${callMatch[1]})`,
          line: localLine,
          description: `Invokes ${callMatch[1]}() inside C++ flow.`,
        });
      }
    }
  }

  const contractTs =
    interfaces.length > 0
      ? interfaces.slice(0, 2).map((i) => i.snippet).join('\n\n')
      : `// Exported C++ symbols from ${path.basename(absPath)}\n${exportedNames.slice(0, 10).map((n) => `// ${n}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'cpp',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: includeRefs.length,
  };

  return {
    language: 'cpp',
    imports,
    exportedNames,
    interfaces,
    fnCount: methods.filter((m) => !m.isCtor).length,
    typeOnlyCount: types.filter((t) => t.kind === 'interface' || t.kind === 'enum').length,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '// Empty C++ file',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'C++ #include',
    mesoProtocol: '#include',
    meta: {
      includeRefs,
      types,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function resolveCppImports(
  info,
  _allInfos,
  knownFilesSet,
  unrealModules = [],
  srcDir = '',
  targetDir = '',
  precomputedLowerMap = null
) {
  const knownLowerMap =
    precomputedLowerMap ??
    (() => {
      const m = new Map();
      for (const norm of knownFilesSet) m.set(norm.toLowerCase(), norm);
      return m;
    })();

  const fileDir = path.dirname(info.absPath);
  const fileNormLower = toPosix(path.resolve(info.absPath)).toLowerCase();
  const owningMod = unrealModules.find((m) =>
    fileNormLower.startsWith(`${m.dirNorm.toLowerCase()}/`)
  );
  const modByName = new Map(unrealModules.map((m) => [m.name.toLowerCase(), m]));

  const searchDirs = [fileDir];
  if (owningMod) {
    const modDir = owningMod.dirNorm.replace(/\//g, path.sep);
    searchDirs.push(
      path.join(modDir, 'Public'),
      path.join(modDir, 'Private'),
      modDir
    );
    for (const depName of owningMod.deps) {
      const depMod = modByName.get(depName.toLowerCase());
      if (depMod) {
        const depDir = depMod.dirNorm.replace(/\//g, path.sep);
        searchDirs.push(path.join(depDir, 'Public'), depDir);
      }
    }
  }
  if (targetDir) {
    searchDirs.push(
      path.join(targetDir, 'Source'),
      path.join(targetDir, 'include'),
      path.join(targetDir, 'src'),
      targetDir
    );
  }
  if (srcDir && srcDir !== targetDir) searchDirs.push(srcDir);

  const uniqueSearchDirs = Array.from(new Set(searchDirs));
  const targetNorms = new Set();
  const unresolvedRelative = [];

  for (const ref of info.meta?.includeRefs ?? []) {
    const specRel = ref.spec.replace(/\//g, path.sep);
    if (/\.generated\.h$/i.test(specRel)) continue;

    let hit = null;
    for (const base of uniqueSearchDirs) {
      const cand = toPosix(path.resolve(base, specRel)).toLowerCase();
      const matched = knownLowerMap.get(cand);
      if (matched && matched !== info.norm) {
        hit = matched;
        break;
      }
    }

    if (hit) {
      targetNorms.add(hit);
    } else if (ref.isDotRelative) {
      const diskPath = path.resolve(fileDir, specRel);
      if (!fs.existsSync(diskPath)) {
        unresolvedRelative.push({ spec: ref.spec, line: ref.line || 1 });
      }
    }
  }

  return {
    targets: Array.from(targetNorms).map((norm) => ({ norm })),
    unresolvedRelative,
  };
}
