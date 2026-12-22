import fs from 'node:fs';
import path from 'node:path';
import {
  buildAstGraph,
  buildBaseLintDiagnostics,
  buildSnippet,
  findBalancedBracketError,
  toPosix,
} from './shared.mjs';

export const CSHARP_EXTS = new Set(['.cs']);
const GENERATED_CS_RE = /\.(g|designer|assemblyinfo)\.cs$/i;

export function isGeneratedCSharpFile(fileName) {
  return GENERATED_CS_RE.test(fileName);
}

export function discoverCSharpProjects(rootDir, ignoreDirs = new Set()) {
  const projects = [];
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
      if (!entry.name.toLowerCase().endsWith('.csproj')) continue;

      const csprojAbs = path.resolve(dir, entry.name);
      let xml = '';
      try {
        xml = fs.readFileSync(csprojAbs, 'utf8');
      } catch {
        continue;
      }
      const name = path.basename(entry.name, path.extname(entry.name));
      const csprojPath = toPosix(csprojAbs);
      const dirNorm = toPosix(path.dirname(csprojAbs));
      const projectRefs = [];

      const lines = xml.split(/\r?\n/);
      for (let idx = 0; idx < lines.length; idx++) {
        const lineText = lines[idx];
        const refRe = /<ProjectReference\s+[^>]*Include\s*=\s*["']([^"']+)["']/gi;
        let m;
        while ((m = refRe.exec(lineText)) !== null) {
          const rawInclude = m[1].trim();
          const resolvedAbs = path.resolve(
            path.dirname(csprojAbs),
            rawInclude.replace(/\\/g, path.sep)
          );
          const targetCsprojNorm = toPosix(resolvedAbs);
          const targetDirNorm = toPosix(path.dirname(resolvedAbs));
          projectRefs.push({
            rawInclude,
            targetCsprojNorm,
            targetDirNorm,
            line: idx + 1,
            exists: fs.existsSync(resolvedAbs),
          });
        }
      }

      const isTestProject =
        /\.(tests?|spec)$/i.test(name) ||
        /Microsoft\.NET\.Test\.Sdk|<IsTestProject>\s*true\s*<\/IsTestProject>/i.test(xml);
      const isExecutable =
        /<OutputType>\s*(?:Exe|WinExe)\s*<\/OutputType>/i.test(xml) ||
        /Sdk\s*=\s*["']Microsoft\.NET\.Sdk\.(?:Web|Worker)["']/i.test(xml);

      projects.push({
        name,
        csprojPath,
        dirNorm,
        projectRefs,
        isTestProject,
        isExecutable,
      });
    }
  }

  visit(rootDir);
  return projects.sort((a, b) => b.dirNorm.length - a.dirNorm.length);
}

function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function collectBraceBlockMembers(lines, declLineIdx) {
  const members = [];
  let started = false;
  let depth = 0;

  for (let i = declLineIdx; i < Math.min(lines.length, declLineIdx + 40); i++) {
    const line = lines[i];
    if (!started) {
      if (line.includes('(') && !line.includes('{') && line.includes(')')) {
        // Primary constructor record parameter list
        const inside = line.match(/\(([^)]*)\)/);
        if (inside && inside[1].trim()) {
          for (const param of inside[1].split(',').slice(0, 6)) {
            const cleaned = param.trim().replace(/\s*=\s*.+$/, '');
            const tok = cleaned.split(/\s+/).pop();
            if (tok) members.push(tok);
          }
        }
      }
      if (line.includes('{')) {
        started = true;
        depth += (line.match(/\{/g) || []).length;
        depth -= (line.match(/\}/g) || []).length;
      }
      continue;
    }

    if (depth === 1) {
      const trimmed = line.trim();
      if (
        trimmed &&
        !trimmed.startsWith('//') &&
        !trimmed.startsWith('[') &&
        !trimmed.startsWith('/*')
      ) {
        const propOrMethod = trimmed.match(
          /^(?:(?:public|internal|protected|private|static|virtual|override|async|abstract|required|readonly)\s+)*[\w<>.,?[\]\s]+?\s+([A-Za-z_]\w*)\s*(?:\(|=>|\{|;|=)/
        );
        if (
          propOrMethod &&
          !['if', 'for', 'foreach', 'while', 'switch', 'return', 'new', 'using'].includes(
            propOrMethod[1]
          )
        ) {
          if (members.length < 6 && !members.includes(propOrMethod[1])) {
            members.push(propOrMethod[1]);
          }
        }
      }
    }

    depth += (line.match(/\{/g) || []).length;
    depth -= (line.match(/\}/g) || []).length;
    if (depth <= 0) break;
  }

  return members;
}

export function classifyCSharpKind(relPosix, extracted) {
  const lower = relPosix.toLowerCase();
  const types = extracted.meta?.types ?? [];
  const hasInterface = types.some((t) => t.kind === 'interface');
  const onlyInterfaces = types.length > 0 && types.every((t) => t.kind === 'interface');
  const onlyDataTypes =
    types.length > 0 &&
    types.every((t) => t.kind === 'record' || t.kind === 'struct' || t.kind === 'enum');

  if (
    lower.includes('contracts/') ||
    lower.includes('interfaces/') ||
    onlyInterfaces ||
    (hasInterface && extracted.fnCount === 0)
  ) {
    return 'contract';
  }
  if (
    lower.includes('models/') ||
    lower.includes('data/') ||
    lower.includes('dtos/') ||
    lower.includes('entities/') ||
    onlyDataTypes
  ) {
    return 'data_model';
  }
  if (
    lower.includes('agent') ||
    lower.includes('worker') ||
    lower.includes('hostedservice') ||
    lower.includes('backgroundservice')
  ) {
    return 'agent_worker';
  }
  return 'logic_core';
}

export function extractCSharpModule(absPath, content) {
  const allLines = content.split(/\r?\n/);
  const imports = [];
  const namespaces = [];
  const types = [];
  const exportedNames = [];
  const interfaces = [];
  const methods = [];

  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx];
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('*')) continue;

    // using directives (explicitly excludes `using (...)` disposable blocks)
    const usingMatch = trimmed.match(
      /^(?:global\s+)?using\s+(?:static\s+)?(?:[A-Za-z_]\w*\s*=\s*)?([A-Za-z_][\w.]*)\s*;/
    );
    if (usingMatch) {
      if (!imports.includes(usingMatch[1])) imports.push(usingMatch[1]);
      continue;
    }

    // namespace declarations (file-scoped `namespace A.B;` or block `namespace A.B {`)
    const nsMatch = trimmed.match(/^namespace\s+([A-Za-z_][\w.]*)\s*[;{]?/);
    if (nsMatch) {
      if (!namespaces.includes(nsMatch[1])) namespaces.push(nsMatch[1]);
      continue;
    }

    // type declarations
    const typeMatch = trimmed.match(
      /^((?:(?:public|internal|private|protected|sealed|abstract|static|partial|readonly)\s+)*)(interface|record|struct|enum|class)\s+([A-Za-z_]\w*)(?:\s*<[^>]+>)?(?:\s*\([^)]*\))?(?:\s*:\s*([^{;]+))?/
    );
    if (typeMatch) {
      const modifiers = typeMatch[1] ?? '';
      const isPrivate = /\bprivate\b/.test(modifiers);
      const kind = typeMatch[2];
      const name = typeMatch[3];
      const bases = typeMatch[4] ? typeMatch[4].trim() : '';
      const members = collectBraceBlockMembers(allLines, idx);
      types.push({ kind, name, bases, line: idx, members, isPrivate });
      if (!isPrivate) {
        if (!exportedNames.includes(name)) exportedNames.push(name);

        const snippetLines = allLines.slice(idx, Math.min(allLines.length, idx + 14));
        interfaces.push({
          name,
          snippet: snippetLines.join('\n').slice(0, 420),
          members,
        });
      }
      continue;
    }

    // method declarations (skip control-flow keywords and property accessors)
    const methodMatch = trimmed.match(
      /^(?:(public|internal|protected|private)\s+)?(?:(?:static|virtual|override|async|abstract|sealed|extern|new)\s+)*[\w<>.,?[\]]+(?:\s+[\w<>.,?[\]]+)?\s+([A-Za-z_]\w*)\s*(?:<[^>]+>)?\s*\([^;]*\)\s*(?:where\s+[^{]+)?(?:\{|=>|$)/
    );
    if (methodMatch) {
      const visibility = methodMatch[1] ?? '';
      const name = methodMatch[2];
      const isControl = [
        'if',
        'for',
        'foreach',
        'while',
        'switch',
        'catch',
        'lock',
        'using',
        'return',
        'throw',
        'new',
      ].includes(name);
      const isCtor = types.some((t) => t.name === name);
      if (!isControl && !trimmed.startsWith('return ') && !trimmed.includes(' = new ')) {
        methods.push({
          name,
          line: idx,
          isPublic: visibility === 'public',
          isCtor,
        });
      }
    }
  }

  const focalMethod =
    methods.find((m) => m.isPublic && !m.isCtor) ??
    methods.find((m) => !m.isCtor) ??
    methods[0] ??
    null;

  const lintDiagnostics = [
    ...findBalancedBracketError(allLines, absPath, 'csharp/syntax-error', 'slash'),
    ...buildBaseLintDiagnostics(allLines, absPath, [
      {
        idPrefix: 'lint-cs-sync',
        rule: 'csharp/sync-over-async',
        regex: /\.(?:Result\b|Wait\s*\(\s*\))/,
        message: 'Sync-over-async blocking (.Result / .Wait()) can deadlock thread pools.',
      },
      {
        idPrefix: 'lint-cs-catch',
        rule: 'csharp/empty-catch',
        regex: /catch(?:\s*\([^)]*\))?\s*\{\s*\}/,
        message: 'Empty catch block silently swallows exceptions.',
      },
    ]),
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

  // Extract up to 4 real control-flow steps inside the focal snippet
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
        description: 'Conditional branch discovered in C# method.',
      });
    } else if (/^switch\b/.test(trimmed)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: trimmed.replace(/\s+/g, ' '),
        line: localLine,
        description: 'Switch dispatch branch discovered in C# method.',
      });
    } else if (/\.(?:Select|Where|ForEach|Aggregate)\s*\(/.test(trimmed) || /^foreach\s*\(/.test(trimmed)) {
      const op = trimmed.match(/\.(Select|Where|ForEach|Aggregate)\s*\(/)?.[1] ?? 'foreach';
      astSteps.push({
        astType: 'MAP',
        label: 'MAP',
        detail: `(${op})`,
        line: localLine,
        description: `Collection transform or iteration (${op}) in C#.`,
      });
    } else if (/^(?:return|throw)\b/.test(trimmed)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: trimmed.replace(/;$/, '').replace(/\s+/g, ' '),
        line: localLine,
        description: 'Returns or throws from C# method execution.',
      });
    } else if (/\bawait\s+/.test(trimmed) || (i > 0 && /\b[A-Z]\w*\.[A-Za-z_]\w*\s*\(/.test(trimmed))) {
      const callMatch = trimmed.match(/([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*\(/);
      astSteps.push({
        astType: 'VERIFY',
        label: 'CALL',
        detail: `(${callMatch ? callMatch[1] : 'call'})`,
        line: localLine,
        description: 'Async or service invocation discovered in C# flow.',
      });
    }
  }

  const primaryNs = namespaces[0] ?? '';
  const contractTs =
    interfaces.length > 0
      ? interfaces
          .slice(0, 2)
          .map((i) => i.snippet)
          .join('\n\n')
      : `// Exported C# symbols from ${path.basename(absPath)}\n${primaryNs ? `namespace ${primaryNs};\n` : ''}${exportedNames.map((n) => `// ${n}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'csharp',
    namespace: primaryNs || null,
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'csharp',
    imports,
    exportedNames,
    interfaces,
    fnCount: methods.filter((m) => !m.isCtor).length,
    typeOnlyCount: types.filter((t) => t.kind === 'interface' || t.kind === 'enum').length,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '// Empty C# file',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'C# using',
    mesoProtocol: 'Type Ref',
    meta: {
      namespaces,
      types,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function buildCSharpNamespaceMap(allInfos) {
  const nsMap = new Map();
  for (const item of allInfos) {
    if (item.language !== 'csharp') continue;
    for (const ns of item.meta?.namespaces ?? []) {
      let list = nsMap.get(ns);
      if (!list) {
        list = [];
        nsMap.set(ns, list);
      }
      list.push(item);
    }
  }
  return nsMap;
}

export function resolveCSharpImports(info, allInfos, precomputedNsMap = null) {
  const nsMap = precomputedNsMap ?? buildCSharpNamespaceMap(allInfos);

  const targetNorms = new Set();
  const content = info.rawContent || '';

  const addReferencedFromCandidates = (candidates, fallbackFirst) => {
    let matchedAny = false;
    for (const cand of candidates) {
      if (cand.norm === info.norm) continue;
      const refsType = cand.exportedNames.some((typeName) =>
        new RegExp(`\\b${escapeRegExp(typeName)}\\b`).test(content)
      );
      if (refsType) {
        targetNorms.add(cand.norm);
        matchedAny = true;
      }
    }
    if (!matchedAny && fallbackFirst) {
      const firstOther = candidates.find((c) => c.norm !== info.norm);
      if (firstOther) targetNorms.add(firstOther.norm);
    }
  };

  for (const usingNs of info.imports) {
    const candidates = nsMap.get(usingNs);
    if (!candidates || candidates.length === 0) continue;
    addReferencedFromCandidates(candidates, true);
  }

  for (const ownNs of info.meta?.namespaces ?? []) {
    const peers = nsMap.get(ownNs);
    if (!peers || peers.length <= 1) continue;
    addReferencedFromCandidates(peers, false);
  }

  return {
    targets: Array.from(targetNorms).map((norm) => ({ norm })),
    unresolvedRelative: [],
  };
}
