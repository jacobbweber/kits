import path from 'node:path';
import ts from './tsRuntime.mjs';
import { buildAstGraph } from './shared.mjs';

const TS_LANG_EXTS = new Set(['.ts', '.tsx', '.mts', '.cts', '.js', '.jsx', '.mjs', '.cjs']);

function detectLanguage(absPath, explicitLang) {
  if (explicitLang) return String(explicitLang).toLowerCase();
  const ext = path.extname(absPath || '').toLowerCase();
  if (TS_LANG_EXTS.has(ext)) return 'typescript';
  if (['.h', '.hpp', '.hh', '.cpp', '.cc', '.cxx', '.inl'].includes(ext)) return 'cpp';
  if (ext === '.cs') return 'csharp';
  if (ext === '.ps1' || ext === '.psm1') return 'powershell';
  if (ext === '.py') return 'python';
  if (ext === '.rs') return 'rust';
  return 'typescript';
}

function worstStatusForRange(diagnostics, startLine, endLine) {
  let worst = 'healthy';
  for (const d of diagnostics || []) {
    const ln = Number(d.line) || 0;
    if (ln < startLine || ln > endLine) continue;
    if (d.severity === 'error') return 'failing';
    if (d.category === 'anomaly' || String(d.rule || '').startsWith('graph/')) {
      if (worst === 'healthy') worst = 'warning';
    } else if (worst === 'healthy') {
      worst = 'warning';
    }
  }
  return worst;
}

function collectControlFlowStepsFromLines(allLines, startLine, endLine, fnName, absPath, diagnostics) {
  const sIdx = Math.max(0, startLine - 1);
  const eIdx = Math.min(allLines.length, Math.max(startLine, endLine));
  const steps = [];
  for (let i = sIdx; i < eIdx && steps.length < 5; i++) {
    const t = (allLines[i] || '').trim();
    if (!t || t.startsWith('//') || t.startsWith('#') || t.startsWith('/*') || t.startsWith('*')) continue;
    const localLine = i - sIdx + 1;
    if (/^(?:if|else\s+if|elif)\b/.test(t)) {
      steps.push({
        astType: 'IF',
        label: 'IF',
        detail: t.replace(/^\s*(?:else\s+)?(?:if|elif)\s*/i, '').slice(0, 22),
        line: localLine,
        description: `Conditional branch at line ${i + 1}.`,
      });
    } else if (/\b(?:for|foreach|while)\b/.test(t) && !t.startsWith('return')) {
      steps.push({
        astType: 'MAP',
        label: 'MAP',
        detail: t.slice(0, 22),
        line: localLine,
        description: `Loop / iteration step at line ${i + 1}.`,
      });
    } else if (/^return\b/.test(t)) {
      steps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: t.replace(/^return\s*/i, '').replace(/;$/, '').slice(0, 22) || '(void)',
        line: localLine,
        description: `Returns output at line ${i + 1}.`,
      });
    } else if (i > sIdx && /\b([A-Za-z_][\w-]*)\s*\(/.test(t) && !/^(?:switch|catch|try|class|function|def|fn)\b/.test(t)) {
      const m = t.match(/\b([A-Za-z_][\w-]*)\s*\(/);
      if (
        m &&
        ![
          'if', 'for', 'while', 'foreach', 'return', 'typeof', 'sizeof',
          // PowerShell cmdlet metadata / parameter header blocks (not runtime calls)
          'param', 'CmdletBinding', 'OutputType', 'Parameter',
          'ValidateNotNullOrEmpty', 'ValidateNotNull', 'ValidateSet',
          'ValidateRange', 'ValidateScript', 'ValidatePattern',
          'Alias', 'SupportsShouldProcess',
        ].includes(m[1]) &&
        !/^\s*\[(?:CmdletBinding|OutputType|Parameter|Validate\w+|Alias)\b/i.test(t)
      ) {
        steps.push({
          astType: 'CALL',
          label: 'CALL',
          detail: `${m[1]}()`.slice(0, 22),
          line: localLine,
          description: `Invokes ${m[1]}() at line ${i + 1}.`,
        });
      }
    }
  }
  const scopedDiags = (diagnostics || []).filter((d) => d.line >= startLine && d.line <= endLine);
  return buildAstGraph(fnName, absPath, steps, scopedDiags, sIdx);
}

function extractTsSymbols(absPath, content, allLines) {
  const sf = ts.createSourceFile(
    absPath,
    content,
    ts.ScriptTarget.Latest,
    true,
    absPath.endsWith('.tsx') || absPath.endsWith('.jsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS
  );

  const lineOf = (pos) => sf.getLineAndCharacterOfPosition(pos).line + 1;
  const hasExportMod = (node) =>
    Boolean(node.modifiers?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword));

  const symbols = [];
  const contracts = [];
  const callRefsBySym = new Map();
  const controlFlowBySymbol = {};

  const recordTsFlow = (symName, bodyNode, startLine, endLine) => {
    const steps = [];
    const sIdx = Math.max(0, startLine - 1);
    const walk = (n) => {
      if (steps.length >= 5) return;
      if (ts.isIfStatement(n)) {
        steps.push({
          astType: 'IF',
          label: 'IF',
          detail: `(${n.expression.getText(sf).replace(/\s+/g, ' ')})`.slice(0, 22),
          line: Math.max(1, lineOf(n.getStart(sf)) - sIdx),
          description: `Conditional branch at line ${lineOf(n.getStart(sf))}.`,
        });
      } else if (
        ts.isForStatement(n) ||
        ts.isForOfStatement(n) ||
        ts.isForInStatement(n) ||
        ts.isWhileStatement(n)
      ) {
        steps.push({
          astType: 'MAP',
          label: 'MAP',
          detail: n.getText(sf).split('\n')[0].slice(0, 22),
          line: Math.max(1, lineOf(n.getStart(sf)) - sIdx),
          description: `Loop at line ${lineOf(n.getStart(sf))}.`,
        });
      } else if (ts.isReturnStatement(n)) {
        steps.push({
          astType: 'RETURN',
          label: 'RETURN',
          detail: n.expression ? n.expression.getText(sf).replace(/\s+/g, ' ').slice(0, 22) : '(void)',
          line: Math.max(1, lineOf(n.getStart(sf)) - sIdx),
          description: `Returns value at line ${lineOf(n.getStart(sf))}.`,
        });
      } else if (
        ts.isCallExpression(n) &&
        ts.isPropertyAccessExpression(n.expression) &&
        ['map', 'filter', 'forEach', 'reduce', 'find', 'some'].includes(n.expression.name.text)
      ) {
        steps.push({
          astType: 'MAP',
          label: 'MAP',
          detail: `.${n.expression.name.text}()`,
          line: Math.max(1, lineOf(n.getStart(sf)) - sIdx),
          description: `Collection transform .${n.expression.name.text}() at line ${lineOf(n.getStart(sf))}.`,
        });
      } else if (ts.isCallExpression(n) && ts.isIdentifier(n.expression)) {
        steps.push({
          astType: 'CALL',
          label: 'CALL',
          detail: `${n.expression.text}()`.slice(0, 22),
          line: Math.max(1, lineOf(n.getStart(sf)) - sIdx),
          description: `Calls ${n.expression.text}() at line ${lineOf(n.getStart(sf))}.`,
        });
      }
      ts.forEachChild(n, walk);
    };
    walk(bodyNode);
    controlFlowBySymbol[symName] = buildAstGraph(symName, absPath, steps, [], sIdx);
  };

  const collectCalls = (bodyNode, symName) => {
    const called = new Set();
    const walk = (n) => {
      if (ts.isCallExpression(n)) {
        if (ts.isIdentifier(n.expression)) {
          called.add(n.expression.text);
        } else if (ts.isPropertyAccessExpression(n.expression)) {
          called.add(n.expression.name.text);
        }
      }
      ts.forEachChild(n, walk);
    };
    walk(bodyNode);
    called.delete(symName);
    callRefsBySym.set(symName, called);
  };

  for (const stmt of sf.statements) {
    if (ts.isFunctionDeclaration(stmt) && stmt.name) {
      const name = stmt.name.text;
      const startLine = lineOf(stmt.getStart(sf));
      const endLine = lineOf(stmt.getEnd());
      const exported = hasExportMod(stmt);
      if (stmt.body) {
        symbols.push({
          name,
          kindLabel: 'FN',
          startLine,
          endLine,
          isExported: exported,
          hasBody: true,
          description: `${exported ? 'Exported' : 'Internal'} function (${endLine - startLine + 1} lines).`,
        });
        collectCalls(stmt.body, name);
        recordTsFlow(name, stmt.body, startLine, endLine);
      } else {
        contracts.push({
          name,
          kindLabel: 'DECL',
          startLine,
          endLine,
          isExported: exported,
          description: `Declared function signature at line ${startLine}.`,
        });
      }
    } else if (ts.isInterfaceDeclaration(stmt) || ts.isTypeAliasDeclaration(stmt) || ts.isEnumDeclaration(stmt)) {
      const name = stmt.name.text;
      const startLine = lineOf(stmt.getStart(sf));
      const endLine = lineOf(stmt.getEnd());
      const kindLabel = ts.isInterfaceDeclaration(stmt)
        ? 'IFACE'
        : ts.isEnumDeclaration(stmt)
          ? 'ENUM'
          : 'TYPE';
      contracts.push({
        name,
        kindLabel,
        startLine,
        endLine,
        isExported: hasExportMod(stmt),
        description: `${kindLabel === 'IFACE' ? 'Interface' : kindLabel === 'ENUM' ? 'Enum' : 'Type alias'} contract (${endLine - startLine + 1} lines).`,
      });
    } else if (ts.isClassDeclaration(stmt) && stmt.name) {
      const name = stmt.name.text;
      const startLine = lineOf(stmt.getStart(sf));
      const endLine = lineOf(stmt.getEnd());
      const exported = hasExportMod(stmt);
      symbols.push({
        name,
        kindLabel: 'CLASS',
        startLine,
        endLine,
        isExported: exported,
        hasBody: true,
        description: `${exported ? 'Exported' : 'Internal'} class (${endLine - startLine + 1} lines).`,
      });
      collectCalls(stmt, name);
      recordTsFlow(name, stmt, startLine, endLine);
    } else if (ts.isVariableStatement(stmt)) {
      const exported = hasExportMod(stmt);
      for (const decl of stmt.declarationList.declarations) {
        if (!ts.isIdentifier(decl.name) || !decl.initializer) continue;
        const init = decl.initializer;
        if (ts.isArrowFunction(init) || ts.isFunctionExpression(init)) {
          const name = decl.name.text;
          const startLine = lineOf(stmt.getStart(sf));
          const endLine = lineOf(stmt.getEnd());
          symbols.push({
            name,
            kindLabel: 'FN',
            startLine,
            endLine,
            isExported: exported,
            hasBody: true,
            description: `${exported ? 'Exported' : 'Internal'} arrow function (${endLine - startLine + 1} lines).`,
          });
          collectCalls(init.body, name);
          recordTsFlow(name, init.body, startLine, endLine);
        }
      }
    }
  }

  return { symbols, contracts, callRefsBySym, controlFlowBySymbol };
}

function findBraceEnd(allLines, startIdx) {
  let depth = 0;
  let seen = false;
  for (let i = startIdx; i < Math.min(allLines.length, startIdx + 260); i++) {
    const line = allLines[i];
    for (const ch of line) {
      if (ch === '{') {
        depth++;
        seen = true;
      } else if (ch === '}') {
        depth--;
        if (seen && depth <= 0) return i + 1;
      }
    }
  }
  return Math.min(allLines.length, startIdx + 20);
}

function extractGenericSymbols(absPath, content, allLines, lang, diagnostics) {
  const isHeader = /\.(?:h|hpp|hh|hxx|inl)$/i.test(absPath);
  const symbols = [];
  const contracts = [];
  const callRefsBySym = new Map();
  const controlFlowBySymbol = {};
  const CONTROL = new Set(['if', 'else', 'for', 'foreach', 'while', 'switch', 'catch', 'return', 'sizeof', 'new', 'delete']);

  for (let i = 0; i < allLines.length; i++) {
    const line = allLines[i];
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('#') || trimmed.startsWith('/*') || trimmed.startsWith('*')) {
      continue;
    }

    if (lang === 'powershell') {
      const fnM = trimmed.match(/^(?:function|filter)\s+([A-Za-z_][\w-]*)/i);
      if (fnM) {
        const endLine = findBraceEnd(allLines, i);
        symbols.push({
          name: fnM[1],
          kindLabel: 'FN',
          startLine: i + 1,
          endLine,
          isExported: true,
          hasBody: true,
          description: `PowerShell function (${endLine - i} lines).`,
        });
        controlFlowBySymbol[fnM[1]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, fnM[1], absPath, diagnostics);
      }
      continue;
    }

    if (lang === 'python') {
      if (/^\s/.test(line)) continue;
      const clsM = trimmed.match(/^class\s+([A-Za-z_]\w*)/);
      if (clsM) {
        let endLine = i + 1;
        for (let k = i + 1; k < Math.min(allLines.length, i + 200); k++) {
          const lt = allLines[k];
          if (lt.trim() && !/^\s/.test(lt)) break;
          endLine = k + 1;
        }
        const isContract = /Protocol|TypedDict|Enum|BaseModel/.test(trimmed) || (i > 0 && /@dataclass/.test(allLines[i - 1]));
        const target = isContract ? contracts : symbols;
        target.push({
          name: clsM[1],
          kindLabel: isContract ? 'TYPE' : 'CLASS',
          startLine: i + 1,
          endLine,
          isExported: !clsM[1].startsWith('_'),
          hasBody: !isContract,
          description: `${isContract ? 'Data / Protocol contract' : 'Python class'} (${endLine - i} lines).`,
        });
        continue;
      }
      const defM = trimmed.match(/^(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(/);
      if (defM) {
        let endLine = i + 1;
        for (let k = i + 1; k < Math.min(allLines.length, i + 200); k++) {
          const lt = allLines[k];
          if (lt.trim() && !/^\s/.test(lt)) break;
          endLine = k + 1;
        }
        symbols.push({
          name: defM[1],
          kindLabel: 'FN',
          startLine: i + 1,
          endLine,
          isExported: !defM[1].startsWith('_'),
          hasBody: true,
          description: `Python function (${endLine - i} lines).`,
        });
        controlFlowBySymbol[defM[1]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, defM[1], absPath, diagnostics);
      }
      continue;
    }

    if (lang === 'rust') {
      const typeM = trimmed.match(/^(pub(?:\([^)]*\))?\s+)?(struct|enum|trait)\s+([A-Za-z_]\w*)/);
      if (typeM) {
        const endLine = trimmed.includes('{') ? findBraceEnd(allLines, i) : i + 1;
        contracts.push({
          name: typeM[3],
          kindLabel: typeM[2].toUpperCase(),
          startLine: i + 1,
          endLine,
          isExported: Boolean(typeM[1]),
          description: `Rust ${typeM[2]} declaration (${endLine - i} lines).`,
        });
        continue;
      }
      const fnM = trimmed.match(/^(pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*[<(]/);
      if (fnM) {
        const endLine = findBraceEnd(allLines, i);
        symbols.push({
          name: fnM[2],
          kindLabel: 'FN',
          startLine: i + 1,
          endLine,
          isExported: Boolean(fnM[1]),
          hasBody: true,
          description: `${fnM[1] ? 'Public' : 'Private'} Rust function (${endLine - i} lines).`,
        });
        controlFlowBySymbol[fnM[2]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, fnM[2], absPath, diagnostics);
      }
      continue;
    }

    // C++ and C#
    if (lang === 'cpp') {
      const tM = trimmed.match(/^(class|struct|enum(?:\s+class)?)\s+(?:[A-Z0-9_]+_API\s+)?([A-Za-z_]\w*)(?:\s*:\s*([^{;]+))?([;{])?/);
      if (tM) {
        const isFwd = tM[4] === ';' && !line.includes('{');
        if (!isFwd) {
          const endLine = line.includes('{') ? findBraceEnd(allLines, i) : i + 1;
          contracts.push({
            name: tM[2],
            kindLabel: tM[1].startsWith('enum') ? 'ENUM' : tM[1].toUpperCase(),
            startLine: i + 1,
            endLine,
            isExported: true,
            description: `C++ ${tM[1]} declaration (${endLine - i} lines).`,
          });
        }
        continue;
      }
      if (!/^\s/.test(line) && !/^(?:return|delete|throw|using|typedef|friend)\b/.test(trimmed)) {
        const oolM = trimmed.match(/^(?:(?:static|inline|virtual|constexpr|const|unsigned|signed)\s+)*[\w:<>,*&\s]*?\b([A-Za-z_]\w*::([A-Za-z_]\w*))\s*\(/);
        if (oolM && !trimmed.endsWith(';') && !CONTROL.has(oolM[2])) {
          const endLine = findBraceEnd(allLines, i);
          symbols.push({
            name: oolM[2],
            kindLabel: 'FN',
            startLine: i + 1,
            endLine,
            isExported: true,
            hasBody: true,
            description: `C++ method ${oolM[1]} (${endLine - i} lines).`,
          });
          controlFlowBySymbol[oolM[2]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, oolM[2], absPath, diagnostics);
          continue;
        }
        const pIdx = trimmed.indexOf('(');
        if (pIdx > 0 && !trimmed.slice(0, pIdx).includes('=')) {
          const isProto = trimmed.endsWith(';');
          const freeM = trimmed.match(
            /^(?:(?:static|inline|constexpr|extern|virtual|friend|JPH_EXPORT)\s+)*[\w:<>,*&\s]+?\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:const|noexcept|override|final)?\s*(?:\{|;)?$/
          );
          if (freeM && !CONTROL.has(freeM[1]) && !/^[A-Z0-9_]+$/.test(freeM[1])) {
            if (isProto && isHeader) {
              contracts.push({
                name: freeM[1],
                kindLabel: 'PROTO',
                startLine: i + 1,
                endLine: i + 1,
                isExported: true,
                description: `Declared C++ header prototype at line ${i + 1}.`,
              });
            } else if (!isProto) {
              const endLine = findBraceEnd(allLines, i);
              symbols.push({
                name: freeM[1],
                kindLabel: 'FN',
                startLine: i + 1,
                endLine,
                isExported: true,
                hasBody: true,
                description: `C++ function (${endLine - i} lines).`,
              });
              controlFlowBySymbol[freeM[1]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, freeM[1], absPath, diagnostics);
            }
          }
        }
      }
      continue;
    }

    if (lang === 'csharp') {
      const tM = trimmed.match(/^(?:public|internal|private|protected)?\s*(?:sealed|abstract|static|partial)?\s*(interface|record|struct|enum|class)\s+([A-Za-z_]\w*)/);
      if (tM) {
        const endLine = line.includes('{') ? findBraceEnd(allLines, i) : i + 1;
        const isContract = ['interface', 'record', 'struct', 'enum'].includes(tM[1]);
        const target = isContract ? contracts : symbols;
        target.push({
          name: tM[2],
          kindLabel: tM[1] === 'interface' ? 'IFACE' : tM[1].toUpperCase(),
          startLine: i + 1,
          endLine,
          isExported: trimmed.startsWith('public'),
          hasBody: !isContract,
          description: `C# ${tM[1]} (${endLine - i} lines).`,
        });
        continue;
      }
      const methM = trimmed.match(/^(?:public|private|internal|protected)\s+(?:static\s+|async\s+|virtual\s+|override\s+)*[\w<>[\],?\s]+\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:\{|=>|$)/);
      if (methM && !CONTROL.has(methM[1])) {
        const endLine = line.includes('=>') ? i + 1 : findBraceEnd(allLines, i);
        symbols.push({
          name: methM[1],
          kindLabel: 'FN',
          startLine: i + 1,
          endLine,
          isExported: trimmed.startsWith('public'),
          hasBody: true,
          description: `C# method (${endLine - i} lines).`,
        });
        controlFlowBySymbol[methM[1]] = collectControlFlowStepsFromLines(allLines, i + 1, endLine, methM[1], absPath, diagnostics);
      }
    }
  }

  // Scan generic symbol bodies for internal calls to sibling symbols
  const symNames = new Set(symbols.map((s) => s.name));
  for (const sym of symbols) {
    const bodyText = allLines.slice(Math.max(0, sym.startLine - 1), sym.endLine).join('\n');
    const called = new Set();
    for (const candidate of symNames) {
      if (candidate === sym.name) continue;
      const escaped = candidate.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&');
      const re = lang === 'powershell' ? new RegExp(`\\b${escaped}\\b`, 'i') : new RegExp(`\\b${escaped}\\s*\\(`);
      if (re.test(bodyText)) called.add(candidate);
    }
    callRefsBySym.set(sym.name, called);
  }

  return { symbols, contracts, callRefsBySym, controlFlowBySymbol };
}

function stackColumnPositions(count, x, maxRows = 6, spaceZ = 1.02, colOffset = 1.75) {
  const out = [];
  if (count <= 0) return out;
  const cols = count > maxRows ? 2 : 1;
  const perCol = Math.ceil(count / cols);
  for (let i = 0; i < count; i++) {
    const col = Math.floor(i / perCol);
    const row = i % perCol;
    const rowsInThisCol = Math.min(perCol, count - col * perCol);
    const px = cols === 1 ? x : x + (col === 0 ? -colOffset / 2 : colOffset / 2);
    const pz = (row - (rowsInThisCol - 1) / 2) * spaceZ;
    const py = rowsInThisCol > 4 ? (row % 2 === 0 ? 0.28 : -0.22) : 0;
    out.push([Number(px.toFixed(2)), Number(py.toFixed(2)), Number(pz.toFixed(2))]);
  }
  return out;
}

/**
 * Build an adaptive Level 3 Micro anatomy graph for any file (zero AI, zero native binaries):
 * - contract_blueprint: headers / interfaces / type contracts + external consumers
 * - symbol_map: multi-function/class files showing Inputs -> Symbols & Internal Calls -> Exports
 * - control_flow: single-function scripts (e.g. PowerShell cmdlets) or fallback
 */
export function buildMicroAnatomy(absPath, content, options = {}) {
  const filePath = String(options.filePath || path.basename(absPath)).replace(/\\/g, '/');
  const lang = detectLanguage(absPath, options.language);
  const diagnostics = Array.isArray(options.diagnostics) ? options.diagnostics : [];
  const callers = Array.isArray(options.callers) ? options.callers : [];
  const imports = Array.isArray(options.imports) ? options.imports : [];
  const allLines = String(content || '').split(/\r?\n/);

  const extracted =
    lang === 'typescript'
      ? extractTsSymbols(absPath, String(content || ''), allLines)
      : extractGenericSymbols(absPath, String(content || ''), allLines, lang, diagnostics);

  const { symbols, contracts, callRefsBySym, controlFlowBySymbol } = extracted;
  const bodySymbols = symbols.filter((s) => s.hasBody !== false);

  // Mode 1: Contract Blueprint (headers, type contracts, interfaces with <= 1 impl body)
  if (contracts.length >= 1 && bodySymbols.length <= 1) {
    const shownContracts = contracts.slice(0, 8);
    const shownConsumers = callers.slice(0, 6);
    const nodes = [];
    const edges = [];

    const cPos = stackColumnPositions(shownContracts.length, shownConsumers.length > 0 ? -1.1 : 0, 5, 1.05, 2.0);
    shownContracts.forEach((c, idx) => {
      nodes.push({
        id: `contract-${idx}`,
        label: c.kindLabel,
        detail: c.name.slice(0, 22),
        kind: 'contract',
        astType: 'SIGN',
        position: cPos[idx],
        codeLines: [c.startLine, c.endLine],
        status: worstStatusForRange(diagnostics, c.startLine, c.endLine),
        description: c.description,
        isExported: c.isExported,
        symbolName: c.name,
      });
    });

    const uPos = stackColumnPositions(shownConsumers.length, 1.9, 5, 1.05, 1.6);
    shownConsumers.forEach((callerName, idx) => {
      const cid = `consumer-${idx}`;
      nodes.push({
        id: cid,
        label: 'CALLER',
        detail: String(callerName).slice(0, 22),
        kind: 'consumer',
        astType: 'CALL',
        position: uPos[idx],
        codeLines: [1, 1],
        status: 'healthy',
        description: `External module importing or referencing ${path.basename(filePath)}.`,
      });
      if (shownContracts.length > 0) {
        edges.push({
          id: `ce-${idx}`,
          source: `contract-${idx % shownContracts.length}`,
          target: cid,
        });
      }
    });

    return {
      filePath,
      mode: 'contract_blueprint',
      title: `${path.basename(filePath)} // CONTRACT BLUEPRINT`,
      summary: `${contracts.length} declared contract(s)/prototype(s) · ${callers.length} external consumer(s).`,
      nodes,
      edges,
      entryNodeId: nodes[0]?.id ?? 'contract-0',
      controlFlowBySymbol,
    };
  }

  // Mode 2: Internal Symbol & Call Map (multi-function / class files)
  if (bodySymbols.length >= 2) {
    const shownInputs = imports.slice(0, 5);
    const shownSymbols = bodySymbols.slice(0, 10);
    const shownExports = Array.from(
      new Set([
        ...bodySymbols.filter((s) => s.isExported).map((s) => s.name),
        ...(Array.isArray(options.exports) ? options.exports : []),
      ])
    ).slice(0, 5);

    const nodes = [];
    const edges = [];
    const symNodeIdByName = new Map();

    const inPos = stackColumnPositions(shownInputs.length, -2.55, 5, 1.0, 1.4);
    shownInputs.forEach((imp, idx) => {
      const id = `in-${idx}`;
      nodes.push({
        id,
        label: 'IN',
        detail: path.basename(String(imp)).slice(0, 20),
        kind: 'input',
        astType: 'ENTRY',
        position: inPos[idx],
        codeLines: [1, 1],
        status: 'healthy',
        description: `Imported dependency: ${imp}`,
      });
    });

    const symPos = stackColumnPositions(shownSymbols.length, 0, 5, 1.02, 2.05);
    shownSymbols.forEach((sym, idx) => {
      const id = `sym-${idx}`;
      symNodeIdByName.set(sym.name, id);
      nodes.push({
        id,
        label: sym.kindLabel,
        detail: sym.name.slice(0, 22),
        kind: 'symbol',
        astType: sym.isExported ? 'VERIFY' : 'MAP',
        position: symPos[idx],
        codeLines: [sym.startLine, sym.endLine],
        status: worstStatusForRange(diagnostics, sym.startLine, sym.endLine),
        description: sym.description,
        isExported: sym.isExported,
        symbolName: sym.name,
      });
    });

    const exPos = stackColumnPositions(shownExports.length, 2.55, 5, 1.0, 1.4);
    shownExports.forEach((expName, idx) => {
      const id = `exp-${idx}`;
      nodes.push({
        id,
        label: 'OUT',
        detail: String(expName).slice(0, 20),
        kind: 'export',
        astType: 'SIGN',
        position: exPos[idx],
        codeLines: [1, 1],
        status: 'healthy',
        description: `Publicly exported symbol: ${expName}`,
      });
      const defId = symNodeIdByName.get(expName);
      if (defId) {
        edges.push({ id: `ex-${idx}`, source: defId, target: id });
      }
    });

    // Connect internal calls between shown symbols
    let internalEdgeCount = 0;
    for (const sym of shownSymbols) {
      const srcId = symNodeIdByName.get(sym.name);
      const calledSet = callRefsBySym.get(sym.name);
      if (!srcId || !calledSet) continue;
      for (const calleeName of calledSet) {
        const dstId = symNodeIdByName.get(calleeName);
        if (!dstId || dstId === srcId) continue;
        edges.push({ id: `ic-${internalEdgeCount++}`, source: srcId, target: dstId });
      }
    }

    // Wire inputs subtly into first central symbol if present
    if (shownSymbols.length > 0) {
      const firstSymId = symNodeIdByName.get(shownSymbols[0].name);
      shownInputs.forEach((_, idx) => {
        if (firstSymId) {
          edges.push({ id: `ie-${idx}`, source: `in-${idx}`, target: firstSymId });
        }
      });
    }

    return {
      filePath,
      mode: 'symbol_map',
      title: `${path.basename(filePath)} // INTERNAL SYMBOL MAP`,
      summary: `${shownInputs.length} input(s) · ${bodySymbols.length} symbol(s) · ${internalEdgeCount} internal call(s) · ${shownExports.length} export(s).`,
      nodes,
      edges,
      entryNodeId: symNodeIdByName.get(shownSymbols[0].name) ?? nodes[0]?.id ?? 'sym-0',
      controlFlowBySymbol,
    };
  }

  // Mode 3: Control-Flow Trace (single-function scripts like PowerShell cmdlets, or fallback)
  const focal = bodySymbols[0];
  const fnName = focal?.name || path.basename(filePath, path.extname(filePath));
  const ast = focal
    ? collectControlFlowStepsFromLines(allLines, focal.startLine, focal.endLine, fnName, absPath, diagnostics)
    : collectControlFlowStepsFromLines(allLines, 1, Math.min(allLines.length, 160), fnName, absPath, diagnostics);

  return {
    filePath,
    mode: 'control_flow',
    title: `${path.basename(filePath)} // CONTROL FLOW`,
    summary: `Single-function control flow trace for ${fnName}() (${ast.nodes.length} steps).`,
    nodes: ast.nodes.map((n) => ({
      ...n,
      kind: 'step',
      symbolName: fnName,
    })),
    edges: ast.edges,
    entryNodeId: ast.entryNodeId,
    controlFlowBySymbol,
  };
}
