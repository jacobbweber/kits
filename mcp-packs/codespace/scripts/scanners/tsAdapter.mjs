import fs from 'node:fs';
import path from 'node:path';
import ts from './tsRuntime.mjs';
import {
  buildAstGraph,
  buildBaseLintDiagnostics,
  buildSnippet,
  findBalancedBracketError,
  toPosix,
} from './shared.mjs';

export const TS_EXTS = new Set([
  '.ts',
  '.tsx',
  '.mts',
  '.cts',
  '.js',
  '.jsx',
]);
const ASSET_EXTS = ['.css', '.scss', '.less', '.json', '.svg', '.png', '.jpg', '.jpeg', '.webp', '.woff2'];

export function resolveTsImports(info, knownFilesSet, knownLowerMap = null) {
  const targetMap = new Map(); // norm -> isLazy (eager false wins over lazy true)
  const addTarget = (norm, isLazy = false) => {
    if (!norm || norm === info.norm) return;
    if (!targetMap.has(norm) || !isLazy) {
      targetMap.set(norm, isLazy);
    }
  };
  const unresolvedRelative = [];
  const importRefs = info.meta?.importRefs ?? info.imports.map((spec) => ({ spec, line: 1, isLazy: false }));
  const lookup = (absCandidate) => {
    const norm = toPosix(path.resolve(absCandidate));
    if (knownLowerMap) return knownLowerMap.get(norm.toLowerCase()) ?? null;
    return knownFilesSet.has(norm) ? norm : null;
  };

  for (const ref of importRefs) {
    const spec = ref.spec;
    const isLazy = Boolean(ref.isLazy);
    if (!spec.startsWith('.')) continue;
    const base = path.resolve(path.dirname(info.absPath), spec);
    const candidates = [
      base,
      `${base}.ts`,
      `${base}.tsx`,
      `${base}.mts`,
      `${base}.cts`,
      `${base}.js`,
      `${base}.jsx`,
      `${base}.mjs`,
      `${base}.cjs`,
      path.join(base, 'index.ts'),
      path.join(base, 'index.tsx'),
      path.join(base, 'index.mts'),
      path.join(base, 'index.js'),
      path.join(base, 'index.mjs'),
    ];
    // TypeScript ESM extension-swap (.js -> .ts/.tsx, .mjs -> .mts, .cjs -> .cts)
    if (/\.(?:js|jsx|mjs|cjs)$/i.test(base)) {
      const noExt = base.replace(/\.(?:js|jsx|mjs|cjs)$/i, '');
      const lowerExt = path.extname(base).toLowerCase();
      if (lowerExt === '.mjs') {
        candidates.unshift(`${noExt}.mts`, `${noExt}.ts`);
      } else if (lowerExt === '.cjs') {
        candidates.unshift(`${noExt}.cts`, `${noExt}.ts`);
      } else {
        candidates.unshift(`${noExt}.ts`, `${noExt}.tsx`, `${noExt}.mts`);
      }
    }

    let matched = false;
    for (const c of candidates) {
      const hit = lookup(c);
      if (hit) {
        addTarget(hit, isLazy);
        matched = true;
        break;
      }
    }
    if (!matched) {
      const existsOnDisk =
        candidates.some((c) => fs.existsSync(c)) ||
        ASSET_EXTS.some((ext) => fs.existsSync(`${base}${ext}`));
      if (!existsOnDisk) {
        unresolvedRelative.push({ spec, line: ref.line || 1 });
      }
    }
  }
  return {
    targets: Array.from(targetMap.entries()).map(([norm, isLazy]) => ({ norm, isLazy })),
    unresolvedRelative,
  };
}

export function classifyTsKind(relPosix, content, extracted) {
  const lower = relPosix.toLowerCase();
  if (lower.includes('types/') || lower.endsWith('types.ts')) return 'contract';
  if (lower.includes('data/') || lower.includes('models/')) return 'data_model';
  if (
    lower.includes('agent') ||
    lower.includes('ghostdiff') ||
    content.includes('GhostDiff')
  ) {
    return 'agent_worker';
  }
  if (extracted.typeOnlyCount > 0 && extracted.fnCount === 0) return 'contract';
  return 'logic_core';
}

function extractTsModuleFast(absPath, content) {
  const allLines = content.split(/\r?\n/);
  const interfaces = [];
  const exportedNames = [];
  const imports = [];
  const importRefs = [];
  let fnCount = 0;
  let typeOnlyCount = 0;
  let focalLine = -1;
  let focalName = '';
  let inBlockComment = false;
  let pendingFrom = false;
  let pendingTypeOnly = false;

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

    // Multi-line import/export ... from '...'
    if (pendingFrom) {
      const fromEnd = trimmed.match(/\bfrom\s+['"]([^'"]+)['"]/);
      if (fromEnd) {
        const spec = fromEnd[1];
        imports.push(spec);
        importRefs.push({ spec, line: idx + 1, isLazy: pendingTypeOnly });
        pendingFrom = false;
        pendingTypeOnly = false;
        continue;
      }
      if (trimmed.includes(';')) {
        pendingFrom = false;
        pendingTypeOnly = false;
      }
      continue;
    }

    if (/^(?:import|export)\s+/.test(trimmed)) {
      const isTypeOnly = /^(?:import|export)\s+type\s+/.test(trimmed);
      const sameLineFrom = trimmed.match(/\bfrom\s+['"]([^'"]+)['"]/);
      if (sameLineFrom) {
        const spec = sameLineFrom[1];
        imports.push(spec);
        importRefs.push({ spec, line: idx + 1, isLazy: isTypeOnly });
        continue;
      }
      const sideEffect = trimmed.match(/^import\s+['"]([^'"]+)['"]/);
      if (sideEffect) {
        const spec = sideEffect[1];
        imports.push(spec);
        importRefs.push({ spec, line: idx + 1, isLazy: false });
        continue;
      }
      if (/^(?:import|export)\s+(?:type\s+)?\{/.test(trimmed) && !trimmed.includes('}')) {
        pendingFrom = true;
        pendingTypeOnly = isTypeOnly;
        continue;
      }
    }

    // Dynamic import('./foo')
    if (trimmed.includes('import(')) {
      const dynRe = /\bimport\s*\(\s*['"](\.[^'"]+)['"]\s*\)/g;
      let m;
      while ((m = dynRe.exec(trimmed)) !== null) {
        imports.push(m[1]);
        importRefs.push({ spec: m[1], line: idx + 1, isLazy: true });
      }
    }

    if (/^export\s+default\b/.test(trimmed)) {
      pushExport('default');
      const defFn = trimmed.match(/^export\s+default\s+(?:async\s+)?function\s*([A-Za-z_]\w*)?/);
      if (defFn) {
        fnCount++;
        if (focalLine < 0) {
          focalLine = idx;
          focalName = defFn[1] || '';
        }
      }
      continue;
    }

    const ifaceMatch = trimmed.match(/^(export\s+)?(interface|type)\s+([A-Za-z_]\w*)/);
    if (ifaceMatch) {
      typeOnlyCount++;
      if (ifaceMatch[1]) {
        const name = ifaceMatch[3];
        pushExport(name);
        if (interfaces.length < 2) {
          interfaces.push({
            name,
            snippet: allLines.slice(idx, Math.min(allLines.length, idx + 8)).join('\n').slice(0, 240),
            members: [],
          });
        }
      }
      continue;
    }

    const fnMatch = trimmed.match(/^(export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)\s*[(<]/);
    if (fnMatch) {
      fnCount++;
      if (fnMatch[1]) pushExport(fnMatch[2]);
      if (focalLine < 0 || (fnMatch[1] && !focalName)) {
        focalLine = idx;
        focalName = fnMatch[2];
      }
      continue;
    }

    const classMatch = trimmed.match(/^(export\s+)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)/);
    if (classMatch) {
      if (classMatch[1]) pushExport(classMatch[2]);
      if (focalLine < 0) {
        focalLine = idx;
        focalName = classMatch[2];
      }
      continue;
    }

    const varMatch = trimmed.match(/^export\s+(?:const|let|var|enum)\s+([A-Za-z_]\w*)/);
    if (varMatch) {
      pushExport(varMatch[1]);
      if (trimmed.includes('=>') || trimmed.includes('function')) {
        fnCount++;
        if (focalLine < 0) {
          focalLine = idx;
          focalName = varMatch[1];
        }
      }
    }
  }

  const lintDiagnostics = buildBaseLintDiagnostics(
    allLines,
    absPath,
    [
      {
        idPrefix: 'lint-any',
        rule: 'ts/type-escape',
        regex: /\b(?:as\s+any|:\s*any\b|as\s+never\b)/,
        message: 'Type assertion bypass detected (any / never).',
      },
    ],
    'slash'
  );

  const snippetStartLine = focalLine >= 0 ? focalLine : 0;
  const { snippetLines, sliceStart, sourceCode } = buildSnippet(
    allLines,
    snippetStartLine,
    24,
    lintDiagnostics
  );

  const astSteps = [];
  for (let i = 0; i < snippetLines.length && astSteps.length < 3; i++) {
    const t = snippetLines[i].trim();
    if (!t || t.startsWith('//') || t.startsWith('*')) continue;
    if (/^if\s*\(/.test(t)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: t.slice(0, 22),
        line: i + 1,
        description: 'Conditional branch discovered in fast scan mode.',
      });
    } else if (/^return\b/.test(t)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: t.slice(0, 22),
        line: i + 1,
        description: 'Returns output from inspected module.',
      });
    }
  }

  const fnName = focalName || path.basename(absPath, path.extname(absPath));
  const contractTs =
    interfaces.length > 0
      ? interfaces.slice(0, 2).map((i) => i.snippet).join('\n\n')
      : `// Exported symbols from ${path.basename(absPath)}\n${exportedNames.slice(0, 6).map((n) => `// ${n}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'typescript',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'typescript',
    imports,
    exportedNames,
    interfaces,
    fnCount,
    typeOnlyCount,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '// Empty module',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'ESM Import',
    mesoProtocol: 'Import',
    meta: {
      importRefs,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function extractTsModule(absPath, content, options = {}) {
  if (options && options.fastMode) {
    return extractTsModuleFast(absPath, content);
  }
  const sourceFile = ts.createSourceFile(
    absPath,
    content,
    ts.ScriptTarget.Latest,
    true,
    absPath.endsWith('.tsx') || absPath.endsWith('.jsx')
      ? ts.ScriptKind.TSX
      : ts.ScriptKind.TS
  );

  const interfaces = [];
  const exportedNames = [];
  const imports = [];
  const importRefs = [];
  let fnCount = 0;
  let typeOnlyCount = 0;
  let focalFn = null;

  function isExported(node) {
    return Boolean(
      node.modifiers &&
        node.modifiers.some((m) => m.kind === ts.SyntaxKind.ExportKeyword)
    );
  }

  ts.forEachChild(sourceFile, (node) => {
    if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
      const spec = node.moduleSpecifier.text;
      const line = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile)).line + 1;
      const isLazy = Boolean(node.importClause?.isTypeOnly);
      imports.push(spec);
      importRefs.push({ spec, line, isLazy });
      return;
    }

    if (
      ts.isExportDeclaration(node) &&
      node.moduleSpecifier &&
      ts.isStringLiteral(node.moduleSpecifier)
    ) {
      const spec = node.moduleSpecifier.text;
      const line = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile)).line + 1;
      const isLazy = Boolean(node.isTypeOnly);
      imports.push(spec);
      importRefs.push({ spec, line, isLazy });
      return;
    }

    if (ts.isExportAssignment(node)) {
      if (!exportedNames.includes('default')) exportedNames.push('default');
      return;
    }

    if (
      (ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node)) &&
      node.modifiers?.some((m) => m.kind === ts.SyntaxKind.DefaultKeyword)
    ) {
      if (!exportedNames.includes('default')) exportedNames.push('default');
      if (ts.isFunctionDeclaration(node)) {
        fnCount++;
        if (!focalFn) focalFn = node;
      }
      if (!node.name) return;
    }

    if (ts.isInterfaceDeclaration(node)) {
      typeOnlyCount++;
      if (isExported(node)) {
        exportedNames.push(node.name.text);
        const members = node.members
          .filter((m) => m.name && ts.isIdentifier(m.name))
          .slice(0, 6)
          .map((m) => m.name.text);
        interfaces.push({
          name: node.name.text,
          snippet: node.getText(sourceFile).slice(0, 420),
          members,
        });
      }
      return;
    }

    if (ts.isTypeAliasDeclaration(node)) {
      typeOnlyCount++;
      if (isExported(node)) {
        exportedNames.push(node.name.text);
        interfaces.push({
          name: node.name.text,
          snippet: node.getText(sourceFile).slice(0, 300),
          members: [],
        });
      }
      return;
    }

    if (ts.isFunctionDeclaration(node) && node.name) {
      fnCount++;
      if (isExported(node)) {
        exportedNames.push(node.name.text);
        if (!focalFn) focalFn = node;
      } else if (!focalFn) {
        focalFn = node;
      }
      return;
    }

    if (ts.isVariableStatement(node) && isExported(node)) {
      for (const decl of node.declarationList.declarations) {
        if (ts.isIdentifier(decl.name)) {
          exportedNames.push(decl.name.text);
          if (
            decl.initializer &&
            (ts.isArrowFunction(decl.initializer) ||
              ts.isFunctionExpression(decl.initializer))
          ) {
            fnCount++;
            if (!focalFn) focalFn = decl.initializer;
          }
        }
      }
    }
  });

  const allLines = content.split(/\r?\n/);
  const parseDiags = (sourceFile.parseDiagnostics ?? []).slice(0, 3).map((d, idx) => {
    const pos = d.start ?? 0;
    const line = sourceFile.getLineAndCharacterOfPosition(pos).line + 1;
    return {
      id: `err-ts-syntax-${path.basename(absPath)}-${line}-${idx}`,
      rule: 'ts/syntax-error',
      severity: 'error',
      line,
      message: ts.flattenDiagnosticMessageText(d.messageText, ' '),
    };
  });

  const lintDiagnostics = [
    ...parseDiags,
    ...buildBaseLintDiagnostics(allLines, absPath, [
      {
        idPrefix: 'lint-any',
        rule: 'ts/type-escape',
        regex: /\b(?:as\s+any|:\s*any\b|as\s+never\b)/,
        message: 'Type assertion bypass detected (any / never).',
      },
    ]),
  ];
  const snippetStartLine = focalFn
    ? sourceFile.getLineAndCharacterOfPosition(focalFn.getStart(sourceFile)).line
    : 0;
  const { snippetLines, sliceStart, sourceCode } = buildSnippet(
    allLines,
    snippetStartLine,
    48,
    lintDiagnostics
  );

  const astSteps = [];
  const fnName =
    focalFn && focalFn.name && ts.isIdentifier(focalFn.name)
      ? focalFn.name.text
      : path.basename(absPath, path.extname(absPath));

  const rootForAst = focalFn && focalFn.body ? focalFn.body : sourceFile;
  const pushStep = (astType, label, detail, node, description) => {
    if (astSteps.length >= 4) return;
    const rawLine =
      sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile)).line;
    const localLine = Math.max(
      1,
      Math.min(snippetLines.length, rawLine - sliceStart + 1)
    );
    astSteps.push({
      astType,
      label,
      detail: detail.slice(0, 22),
      line: localLine,
      description,
    });
  };

  function walkAst(node) {
    if (astSteps.length >= 4) return;
    if (ts.isIfStatement(node)) {
      pushStep(
        'IF',
        'IF',
        `(${node.expression.getText(sourceFile).replace(/\s+/g, ' ')})`,
        node,
        'Conditional branch discovered via TypeScript AST.'
      );
    } else if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ['map', 'filter', 'forEach', 'reduce'].includes(
        node.expression.name.text
      )
    ) {
      pushStep(
        'MAP',
        'MAP',
        `(.${node.expression.name.text})`,
        node,
        `Collection transform using .${node.expression.name.text}().`
      );
    } else if (ts.isReturnStatement(node)) {
      pushStep(
        'RETURN',
        'RETURN',
        node.expression
          ? `(${node.expression.getText(sourceFile).replace(/\s+/g, ' ')})`
          : '(void)',
        node,
        'Returns output from the inspected module/function.'
      );
    } else if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
      pushStep(
        'VERIFY',
        'CALL',
        `(${node.expression.text})`,
        node,
        `Invokes ${node.expression.text}() inside live execution flow.`
      );
    }
    ts.forEachChild(node, walkAst);
  }
  walkAst(rootForAst);

  const contractTs =
    interfaces.length > 0
      ? interfaces
          .slice(0, 2)
          .map((i) => i.snippet)
          .join('\n\n')
      : `// Exported symbols from ${path.basename(absPath)}\nexport interface ModuleExports {\n${(exportedNames.length ? exportedNames.slice(0, 6) : ['default']).map((n) => `  ${n}: unknown;`).join('\n')}\n}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'typescript',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'typescript',
    imports,
    exportedNames,
    interfaces,
    fnCount,
    typeOnlyCount,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '// Empty module',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'ESM Import',
    mesoProtocol: 'Import',
    meta: {
      importRefs,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}
