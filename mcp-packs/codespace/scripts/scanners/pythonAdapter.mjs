import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {
  buildAstGraph,
  buildBaseLintDiagnostics,
  buildSnippet,
  findBalancedBracketError,
  toPosix,
} from './shared.mjs';

export const PYTHON_EXTS = new Set(['.py']);

const PY_VALIDATE_SCRIPT = `
import ast, json, sys
raw = sys.stdin.read()
if not raw.strip():
    print("{}")
    raise SystemExit(0)
paths = json.loads(raw)
out = {}
for p in paths:
    try:
        with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
            src = f.read()
        ast.parse(src, filename=p)
    except SyntaxError as e:
        out[p] = [{
            "rule": "py/syntax-error",
            "severity": "error",
            "category": "syntax",
            "line": max(1, int(e.lineno or 1)),
            "message": f"{type(e).__name__}: {e.msg}"
        }]
    except OSError:
        continue
print(json.dumps(out))
`;

export function buildPythonIndex(knownFilesSet) {
  const knownLowerMap = new Map();
  const suffixMap = new Map();

  for (const norm of knownFilesSet) {
    const lower = norm.toLowerCase();
    knownLowerMap.set(lower, norm);
    if (!lower.endsWith('.py')) continue;

    const parts = lower.split('/').filter(Boolean);
    const maxSegs = Math.min(4, parts.length);
    for (let len = 1; len <= maxSegs; len++) {
      const suffix = `/${parts.slice(parts.length - len).join('/')}`;
      let list = suffixMap.get(suffix);
      if (!list) {
        list = [];
        suffixMap.set(suffix, list);
      }
      list.push(norm);
    }
  }

  return { knownLowerMap, suffixMap };
}

export function batchValidatePythonFiles(absPaths) {
  if (!absPaths || absPaths.length === 0) return new Map();
  if (absPaths.length > 3000) return null;
  const inputJson = JSON.stringify(absPaths);
  const timeoutMs = Math.min(15000, 5000 + Math.ceil(absPaths.length / 250) * 1000);
  const runners = [
    ['python', ['-B', '-c', PY_VALIDATE_SCRIPT]],
    ['python3', ['-B', '-c', PY_VALIDATE_SCRIPT]],
    ['py', ['-3', '-B', '-c', PY_VALIDATE_SCRIPT]],
  ];

  for (const [cmd, args] of runners) {
    try {
      const stdout = execFileSync(cmd, args, {
        input: inputJson,
        encoding: 'utf8',
        timeout: timeoutMs,
        maxBuffer: 16 * 1024 * 1024,
        shell: false,
        windowsHide: true,
        stdio: ['pipe', 'pipe', 'ignore'],
      });
      const trimmed = (stdout || '').trim();
      if (!trimmed) return new Map();
      const parsed = JSON.parse(trimmed);
      const map = new Map();
      for (const [rawPath, list] of Object.entries(parsed)) {
        if (!Array.isArray(list)) continue;
        const normKey = toPosix(path.resolve(rawPath)).toLowerCase();
        map.set(
          normKey,
          list.map((item, idx) => ({
            id: `err-py-syntax-${path.basename(rawPath)}-${item.line}-${idx}`,
            rule: String(item.rule || 'py/syntax-error'),
            severity: 'error',
            category: 'syntax',
            line: Math.max(1, Number(item.line) || 1),
            message: String(item.message || 'Python syntax error.'),
          }))
        );
      }
      return map;
    } catch (err) {
      if (err && (err.killed || err.code === 'ETIMEDOUT')) {
        break;
      }
      // Try next python runner or fall back to pure-JS bracket balance check
    }
  }

  return null;
}

function collectPythonClassMembers(lines, classLineIdx) {
  const members = [];
  const baseIndent = (lines[classLineIdx].match(/^\s*/) || [''])[0].length;

  for (let i = classLineIdx + 1; i < Math.min(lines.length, classLineIdx + 40); i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const indent = (line.match(/^\s*/) || [''])[0].length;
    if (indent <= baseIndent) break;

    if (indent <= baseIndent + 4) {
      const defMatch = trimmed.match(/^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(/);
      if (defMatch && !defMatch[1].startsWith('__') && members.length < 6) {
        members.push(defMatch[1]);
        continue;
      }
      const fieldMatch = trimmed.match(/^([A-Za-z_]\w*)\s*:\s*[^=]+/);
      if (fieldMatch && !fieldMatch[1].startsWith('_') && members.length < 6) {
        members.push(fieldMatch[1]);
      }
    }
  }
  return members;
}

export function classifyPythonKind(relPosix, extracted) {
  const lower = relPosix.toLowerCase();
  const classes = extracted.meta?.classes ?? [];
  const isContractClass = (c) =>
    /\b(Protocol|TypedDict|ABC)\b/.test(c.bases);
  const isDataClass = (c) =>
    c.decorators.some((d) => d.includes('dataclass')) ||
    /\b(BaseModel|NamedTuple|Enum)\b/.test(c.bases);

  if (
    lower.includes('contracts/') ||
    lower.includes('schemas/') ||
    lower.endsWith('/types.py') ||
    lower === 'types.py' ||
    (classes.length > 0 && classes.every(isContractClass))
  ) {
    return 'contract';
  }
  if (
    lower.includes('models/') ||
    lower.includes('data/') ||
    (classes.length > 0 && classes.every(isDataClass))
  ) {
    return 'data_model';
  }
  if (
    lower.includes('agent') ||
    lower.includes('worker') ||
    lower.includes('pipeline')
  ) {
    return 'agent_worker';
  }
  return 'logic_core';
}

export function extractPythonModule(absPath, content, externalErrors = null) {
  const allLines = content.split(/\r?\n/);
  const imports = [];
  const rawImports = [];
  const classes = [];
  const functions = [];
  const topSymbols = [];
  const allExports = [];
  const interfaces = [];
  let pendingDecorators = [];
  let inTypeChecking = false;
  let tripleDelim = null;

  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx];
    const trimmed = line.trim();

    // Skip lines inside triple-quoted docstrings / multiline string literals
    if (tripleDelim !== null) {
      if (trimmed.includes(tripleDelim)) {
        tripleDelim = null;
      }
      continue;
    }
    if (trimmed.startsWith('"""') || trimmed.startsWith("'''")) {
      const delim = trimmed.slice(0, 3);
      const rest = trimmed.slice(3);
      if (!rest.includes(delim)) {
        tripleDelim = delim;
      }
      continue;
    }

    if (!trimmed || trimmed.startsWith('#')) continue;
    const indent = (line.match(/^\s*/) || [''])[0].length;

    if (indent === 0) {
      if (/^if\s+(?:typing\.)?TYPE_CHECKING\s*:/.test(trimmed)) {
        inTypeChecking = true;
        pendingDecorators = [];
        continue;
      }
      inTypeChecking = false;
    }

    const isLazy = indent > 0 || inTypeChecking;

    if (indent === 0 && trimmed.startsWith('@')) {
      pendingDecorators.push(trimmed);
      continue;
    }

    // __all__ = [...]
    const allMatch = trimmed.match(/^__all__\s*=\s*\[([^\]]+)\]/);
    if (allMatch) {
      for (const m of allMatch[1].matchAll(/["']([^"']+)["']/g)) {
        allExports.push(m[1]);
      }
      pendingDecorators = [];
      continue;
    }

    // from ... import ... (supports multi-line parenthesized imports)
    const fromMatch = trimmed.match(/^from\s+(\.*)?([A-Za-z0-9_.]*)\s+import\s+(.+)$/);
    if (fromMatch) {
      const dots = (fromMatch[1] || '').length;
      const mod = fromMatch[2] || '';
      let importedRaw = fromMatch[3];
      if (importedRaw.includes('(') && !importedRaw.includes(')')) {
        const parts = [importedRaw];
        for (let k = idx + 1; k < Math.min(allLines.length, idx + 13); k++) {
          const nextTrim = allLines[k].trim();
          parts.push(nextTrim);
          if (nextTrim.includes(')')) break;
        }
        importedRaw = parts.join(' ');
      }
      const importedPart = importedRaw.replace(/[()]/g, '');
      const names = importedPart
        .split(',')
        .map((s) => s.trim().split(/\s+as\s+/)[0].trim())
        .filter((s) => s && s !== '*' && !s.startsWith('#'));
      const spec = `${'.'.repeat(dots)}${mod}`;
      if (spec) imports.push(spec);
      rawImports.push({ dots, module: mod, names, line: idx + 1, isLazy });
      pendingDecorators = [];
      continue;
    }

    // import a, b as c
    const impMatch = trimmed.match(/^import\s+([A-Za-z0-9_.,\s]+)$/);
    if (impMatch) {
      for (const part of impMatch[1].split(',')) {
        const mod = part.trim().split(/\s+as\s+/)[0].trim();
        if (mod) {
          imports.push(mod);
          rawImports.push({ dots: 0, module: mod, names: [], line: idx + 1, isLazy });
        }
      }
      pendingDecorators = [];
      continue;
    }

    // class declaration
    const classMatch = trimmed.match(/^class\s+([A-Za-z_]\w*)(?:\(([^)]*)\))?\s*:/);
    if (classMatch && indent === 0) {
      const name = classMatch[1];
      const bases = classMatch[2]?.trim() ?? '';
      const members = collectPythonClassMembers(allLines, idx);
      classes.push({
        name,
        bases,
        line: idx,
        decorators: pendingDecorators,
        members,
      });
      if (!name.startsWith('_')) topSymbols.push(name);
      const snippet = allLines
        .slice(Math.max(0, idx - pendingDecorators.length), Math.min(allLines.length, idx + 12))
        .join('\n')
        .slice(0, 420);
      interfaces.push({ name, snippet, members });
      pendingDecorators = [];
      continue;
    }

    // def / async def
    const defMatch = trimmed.match(/^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(/);
    if (defMatch) {
      const name = defMatch[1];
      functions.push({ name, line: idx, isTopLevel: indent === 0 });
      if (indent === 0 && !name.startsWith('_')) {
        topSymbols.push(name);
      }
      pendingDecorators = [];
      continue;
    }

    if (indent === 0) {
      pendingDecorators = [];
    }
  }

  const exportedNames =
    allExports.length > 0 ? Array.from(new Set(allExports)) : Array.from(new Set(topSymbols));

  const focalFn =
    functions.find((f) => f.isTopLevel && !f.name.startsWith('__')) ??
    functions.find((f) => !f.name.startsWith('__')) ??
    functions[0] ??
    null;

  const syntaxErrors = Array.isArray(externalErrors)
    ? externalErrors
    : findBalancedBracketError(allLines, absPath, 'py/syntax-error', 'python');

  const lintDiagnostics = [
    ...syntaxErrors.slice(0, 5),
    ...buildBaseLintDiagnostics(
      allLines,
      absPath,
      [
        {
          idPrefix: 'lint-py-except',
          rule: 'py/bare-except',
          regex: /^\s*except\s*:/,
          codeOnly: true,
          message: 'Bare except clause catches BaseException/KeyboardInterrupt; catch specific types.',
        },
        {
          idPrefix: 'lint-py-eval',
          rule: 'py/eval-exec',
          regex: /\b(?:eval|exec)\s*\(/,
          codeOnly: true,
          message: 'Dynamic eval()/exec() introduces arbitrary code execution risk.',
        },
      ],
      'python'
    ),
  ];

  const snippetStartLine = focalFn
    ? focalFn.line
    : classes[0]
      ? classes[0].line
      : 0;
  const { snippetLines, sliceStart, sourceCode } = buildSnippet(
    allLines,
    snippetStartLine,
    48,
    lintDiagnostics
  );
  const fnName =
    focalFn?.name ??
    classes[0]?.name ??
    path.basename(absPath, path.extname(absPath));

  const astSteps = [];
  for (let i = 0; i < snippetLines.length && astSteps.length < 4; i++) {
    const trimmed = snippetLines[i].trim();
    if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('"""') || trimmed.startsWith("'''")) {
      continue;
    }
    const localLine = i + 1;

    if (/^(?:if|elif)\s+(.+):/.test(trimmed)) {
      const cond = trimmed.match(/^(?:if|elif)\s+(.+):/)?.[1] ?? trimmed;
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: `(${cond.replace(/\s+/g, ' ')})`,
        line: localLine,
        description: 'Conditional branch discovered in Python function.',
      });
    } else if (/^match\s+/.test(trimmed)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: trimmed.replace(/:$/, ''),
        line: localLine,
        description: 'Pattern match branch discovered in Python function.',
      });
    } else if (/^(?:async\s+)?for\s+/.test(trimmed) || /\b(?:map|filter)\s*\(/.test(trimmed)) {
      const forMatch = trimmed.match(/^(?:async\s+)?for\s+([A-Za-z_][\w,\s()]*?)\s+in\b/);
      const detail = forMatch
        ? `for ${forMatch[1].replace(/\s+/g, ' ').trim()}`.slice(0, 22)
        : trimmed.replace(/:$/, '').slice(0, 22);
      astSteps.push({
        astType: 'MAP',
        label: 'MAP',
        detail,
        line: localLine,
        description: 'Iteration or collection transform in Python.',
      });
    } else if (/^(?:return|raise)\b/.test(trimmed)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: trimmed.replace(/\s+/g, ' '),
        line: localLine,
        description: 'Returns output or raises exception in Python.',
      });
    } else if (/\bawait\s+/.test(trimmed) || (i > 0 && !/^(?:async\s+)?def\b/.test(trimmed) && /\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*\(/.test(trimmed))) {
      const callMatch = trimmed.match(/([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*\(/);
      astSteps.push({
        astType: 'VERIFY',
        label: 'CALL',
        detail: `(${callMatch ? callMatch[1] : 'call'})`,
        line: localLine,
        description: 'Function or awaitable call discovered in Python flow.',
      });
    }
  }

  const contractTs =
    interfaces.length > 0
      ? interfaces
          .slice(0, 2)
          .map((i) => i.snippet)
          .join('\n\n')
      : `# Exported Python symbols from ${path.basename(absPath)}\n${exportedNames.map((n) => `# ${n}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'python',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'python',
    imports,
    exportedNames,
    interfaces,
    fnCount: functions.length,
    typeOnlyCount: classes.filter((c) => /\b(Protocol|TypedDict|Enum)\b/.test(c.bases)).length,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '# Empty Python module',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'Py Import',
    mesoProtocol: 'Import',
    meta: {
      rawImports,
      classes,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function resolvePythonImports(
  info,
  _allInfos,
  srcDir,
  targetDir,
  knownFilesSet,
  pythonIndex = null
) {
  const { knownLowerMap, suffixMap } = pythonIndex ?? buildPythonIndex(knownFilesSet);

  const checkCandidate = (baseNoExt) => {
    const candidates = [`${baseNoExt}.py`, path.join(baseNoExt, '__init__.py')];
    for (const c of candidates) {
      const hit = knownLowerMap.get(toPosix(path.resolve(c)).toLowerCase());
      if (hit && hit !== info.norm) return hit;
    }
    return null;
  };

  const existsCandidateOnDisk = (baseNoExt) =>
    fs.existsSync(`${baseNoExt}.py`) ||
    fs.existsSync(path.join(baseNoExt, '__init__.py')) ||
    (fs.existsSync(baseNoExt) && fs.statSync(baseNoExt).isDirectory());

  const targetMap = new Map(); // norm -> isLazy (false/eager wins over true/lazy)
  const addTarget = (norm, isLazy = false) => {
    if (!norm || norm === info.norm) return;
    if (!targetMap.has(norm) || !isLazy) {
      targetMap.set(norm, isLazy);
    }
  };
  const unresolvedRelative = [];
  const roots = srcDir && srcDir !== targetDir ? [srcDir, targetDir] : [targetDir];

  for (const imp of info.meta?.rawImports ?? []) {
    const isLazy = Boolean(imp.isLazy);
    const modParts = imp.module ? imp.module.split('.').filter(Boolean) : [];
    if (imp.dots > 0) {
      let baseDir = path.dirname(info.absPath);
      for (let i = 1; i < imp.dots; i++) {
        baseDir = path.dirname(baseDir);
      }
      const modBase = path.join(baseDir, ...modParts);
      const hit = checkCandidate(modBase);
      if (hit) {
        addTarget(hit, isLazy);
      } else {
        let resolvedAnySub = false;
        for (const name of imp.names) {
          const subHit = checkCandidate(path.join(modBase, name));
          if (subHit) {
            addTarget(subHit, isLazy);
            resolvedAnySub = true;
          }
        }
        if (!resolvedAnySub) {
          const diskOk =
            existsCandidateOnDisk(modBase) ||
            imp.names.some((name) => existsCandidateOnDisk(path.join(modBase, name)));
          if (!diskOk) {
            unresolvedRelative.push({
              spec: `${'.'.repeat(imp.dots)}${imp.module}`,
              line: imp.line || 1,
            });
          }
        }
      }
      continue;
    }

    // Absolute/package import resolved against srcDir and targetDir
    let resolvedExact = false;
    if (modParts.length > 0) {
      for (const root of roots) {
        const modBase = path.join(root, ...modParts);
        const hit = checkCandidate(modBase);
        if (hit) {
          addTarget(hit, isLazy);
          resolvedExact = true;
          continue;
        }
        for (const name of imp.names) {
          const subHit = checkCandidate(path.join(modBase, name));
          if (subHit) {
            addTarget(subHit, isLazy);
            resolvedExact = true;
          }
        }
      }
    }

    // O(1) suffix map fallback for nested package roots (only when exact root match missed)
    if (!resolvedExact && modParts.length > 0 && modParts.length <= 4) {
      const joined = modParts.join('/').toLowerCase();
      const pyHits = suffixMap.get(`/${joined}.py`);
      if (pyHits && pyHits.length <= 6) {
        for (const norm of pyHits) addTarget(norm, isLazy);
      }
      if (modParts.length <= 3) {
        const initHits = suffixMap.get(`/${joined}/__init__.py`);
        if (initHits && initHits.length <= 6) {
          for (const norm of initHits) addTarget(norm, isLazy);
        }
      }
    }
  }

  return {
    targets: Array.from(targetMap.entries()).map(([norm, isLazy]) => ({
      norm,
      isLazy,
    })),
    unresolvedRelative,
  };
}
