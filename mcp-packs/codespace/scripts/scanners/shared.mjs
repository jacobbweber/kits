import path from 'node:path';

export const AST_NODE_POSITIONS = [
  [-2.05, 0.1, 0.1],
  [-0.85, 0.72, -0.35],
  [0.55, 1.15, -0.25],
  [0.9, -0.2, 0.42],
  [1.95, -1.05, 0.1],
];

export function toPosix(p) {
  return p.split(path.sep).join('/');
}

export function buildSnippet(
  allLines,
  startLine = 0,
  maxLines = 48,
  lintDiagnostics = []
) {
  let sliceStart = Math.max(0, startLine);
  const firstError = lintDiagnostics.find((d) => d.severity === 'error' && (d.line || 0) >= 1);
  if (
    firstError &&
    (firstError.line < sliceStart + 1 || firstError.line > sliceStart + 280)
  ) {
    sliceStart = Math.max(0, firstError.line - 12);
  }
  const lineLints = lintDiagnostics.filter((d) => d.rule !== 'size/large-module');
  const maxLineLint = lineLints.reduce((max, d) => Math.max(max, d.line || 0), 0);
  const effectiveMax =
    maxLineLint > sliceStart && maxLineLint <= sliceStart + 290
      ? Math.min(300, Math.max(maxLines, maxLineLint - sliceStart + 8))
      : maxLines;
  const sliceEnd = Math.min(allLines.length, sliceStart + effectiveMax);
  const snippetLines = allLines.slice(sliceStart, sliceEnd);
  return {
    snippetLines,
    sliceStart,
    sourceCode: snippetLines.join('\n'),
  };
}

export function stripQuotedAndCommentText(line, commentStyle = 'python') {
  const isHash = commentStyle === 'python' || commentStyle === 'hash' || commentStyle === 'powershell';
  const isSlash = commentStyle === 'slash';
  const isPowerShell = commentStyle === 'powershell';
  let out = '';
  let inSingle = false;
  let inDouble = false;

  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    const next = line[i + 1];
    if (inSingle) {
      if (isPowerShell) {
        if (ch === "'") {
          if (next === "'") {
            i++;
            continue;
          }
          inSingle = false;
          out += "'";
        }
      } else {
        if (ch === '\\') {
          i++;
          continue;
        }
        if (ch === "'") {
          inSingle = false;
          out += "'";
        }
      }
      continue;
    }
    if (inDouble) {
      if (isPowerShell) {
        if (ch === '`') {
          i++;
          continue;
        }
        if (ch === '"') {
          inDouble = false;
          out += '"';
        }
      } else {
        if (ch === '\\') {
          i++;
          continue;
        }
        if (ch === '"') {
          inDouble = false;
          out += '"';
        }
      }
      continue;
    }
    if (isHash && ch === '#') break;
    if (isSlash && ch === '/' && next === '/') break;
    if (ch === "'") {
      inSingle = true;
      out += "'";
      continue;
    }
    if (ch === '"') {
      inDouble = true;
      out += '"';
      continue;
    }
    out += ch;
  }
  return out;
}

export function findBalancedBracketError(allLines, filePath, rule, commentStyle = 'slash') {
  const stack = [];
  const pairs = { '{': '}', '(': ')', '[': ']' };
  const closers = { '}': '{', ')': '(', ']': '[' };

  let inBlockComment = false;
  let rustBlockDepth = 0;
  let inSingle = false;
  let inDouble = false;
  let inVerbatimString = false;
  let rawStringQuotes = 0;
  let rustRawHashes = -1; // >= 0 when inside Rust raw string r#"..."#
  let inHereString = null; // '"' | "'" for PowerShell @"..."@ / @'...'@
  let pythonTriple = null; // '"""' | "'''"
  let cppRawEnd = null; // ')' + delim + '"' for C++11 raw string literals R"delim(...)delim"
  let inCppDirective = false; // '\'-continued C++ preprocessor directive
  const cppIfStack = []; // { skipping: boolean } for #if/#ifdef/#ifndef/#elif/#else/#endif

  const isRust = commentStyle === 'rust';
  const isCpp = commentStyle === 'cpp';
  const isSlash = commentStyle === 'slash' || isRust || isCpp;
  const isPowerShell = commentStyle === 'powershell';
  const isPython = commentStyle === 'python';
  const isHash = commentStyle === 'hash' || isPowerShell || isPython;

  for (let i = 0; i < allLines.length; i++) {
    const line = allLines[i];

    // PowerShell here-string terminator must start at column 0
    if (inHereString !== null) {
      if (line.startsWith(`${inHereString}@`)) {
        inHereString = null;
      }
      continue;
    }

    // C++ preprocessor directive & conditional branch tracking (first branch wins)
    if (isCpp && !inBlockComment && cppRawEnd === null) {
      if (inCppDirective) {
        inCppDirective = line.trimEnd().endsWith('\\');
        continue;
      }
      const trimmedLine = line.trim();
      if (trimmedLine.startsWith('#')) {
        const dirMatch = trimmedLine.match(/^#\s*([a-z]+)/);
        const dir = dirMatch?.[1] ?? '';
        if (dir === 'if' || dir === 'ifdef' || dir === 'ifndef') {
          cppIfStack.push({ skipping: false });
        } else if ((dir === 'else' || dir === 'elif') && cppIfStack.length > 0) {
          cppIfStack[cppIfStack.length - 1].skipping = true;
        } else if (dir === 'endif' && cppIfStack.length > 0) {
          cppIfStack.pop();
        }
        inCppDirective = line.trimEnd().endsWith('\\');
        continue;
      }
      if (cppIfStack.some((f) => f.skipping)) {
        continue;
      }
    }

    for (let j = 0; j < line.length; j++) {
      const ch = line[j];
      const next = line[j + 1];
      const next2 = line[j + 2];

      // Block comment handling (nested depth in Rust)
      if (isRust && rustBlockDepth > 0) {
        if (ch === '/' && next === '*') {
          rustBlockDepth++;
          j++;
        } else if (ch === '*' && next === '/') {
          rustBlockDepth--;
          j++;
        }
        continue;
      }
      if (inBlockComment) {
        if (isSlash && ch === '*' && next === '/') {
          inBlockComment = false;
          j++;
        } else if (isPowerShell && ch === '#' && next === '>') {
          inBlockComment = false;
          j++;
        }
        continue;
      }

      // C++11 raw string literal body: R"delim(...)delim"
      if (isCpp && cppRawEnd !== null) {
        if (line.startsWith(cppRawEnd, j)) {
          j += cppRawEnd.length - 1;
          cppRawEnd = null;
        }
        continue;
      }

      // Rust raw string literal (r"...", r#"..."#, br#"..."#)
      if (isRust && rustRawHashes >= 0) {
        if (ch === '"') {
          let hashes = 0;
          while (j + 1 + hashes < line.length && line[j + 1 + hashes] === '#') hashes++;
          if (hashes >= rustRawHashes) {
            j += rustRawHashes;
            rustRawHashes = -1;
          }
        }
        continue;
      }

      // C# raw string literal ("""...""")
      if (rawStringQuotes > 0) {
        if (ch === '"') {
          let run = 0;
          while (j + run < line.length && line[j + run] === '"') run++;
          if (run >= rawStringQuotes) {
            rawStringQuotes = 0;
            j += run - 1;
            continue;
          }
          j += run - 1;
        }
        continue;
      }

      // Python triple-quoted string ("""...""" or '''...''')
      if (pythonTriple !== null) {
        if (ch === '\\') {
          j++;
          continue;
        }
        if (
          ch === pythonTriple[0] &&
          next === pythonTriple[1] &&
          next2 === pythonTriple[2]
        ) {
          pythonTriple = null;
          j += 2;
        }
        continue;
      }

      // C# verbatim string (@"..." / $@"..." / @$"...")
      if (inVerbatimString) {
        if (ch === '"') {
          if (next === '"') {
            j++;
            continue;
          }
          inVerbatimString = false;
        }
        continue;
      }

      // Normal string / char literals
      if (inSingle) {
        if (isPowerShell) {
          if (ch === "'") {
            if (next === "'") {
              j++;
              continue;
            }
            inSingle = false;
          }
        } else {
          if (ch === '\\') {
            j++;
            continue;
          }
          if (ch === "'") {
            inSingle = false;
          }
        }
        continue;
      }

      if (inDouble) {
        if (isPowerShell) {
          if (ch === '`') {
            j++;
            continue;
          }
          if (ch === '"') {
            inDouble = false;
          }
        } else {
          if (ch === '\\') {
            j++;
            continue;
          }
          if (ch === '"') {
            inDouble = false;
          }
        }
        continue;
      }

      // Outside all strings/comments: detect comment starts
      if (isSlash && ch === '/' && next === '/') break;
      if (isSlash && ch === '/' && next === '*') {
        if (isRust) {
          rustBlockDepth = 1;
        } else {
          inBlockComment = true;
        }
        j++;
        continue;
      }
      if (isPowerShell && ch === '<' && next === '#') {
        inBlockComment = true;
        j++;
        continue;
      }
      if (isHash && ch === '#') break;

      // PowerShell here-string start: @" or @' at end of line (optional trailing whitespace)
      if (isPowerShell && ch === '@' && (next === '"' || next === "'")) {
        if (line.slice(j + 2).trim() === '') {
          inHereString = next;
          break;
        }
      }

      // Rust raw string literal start: r"...", r#"..."#, br"...", br#"..."#, cr"..."
      if (isRust && (ch === 'r' || ((ch === 'b' || ch === 'c') && next === 'r'))) {
        const prev = j > 0 ? line[j - 1] : '';
        const isIdentPrev = /[A-Za-z0-9_]/.test(prev);
        if (!isIdentPrev) {
          const rIdx = ch === 'r' ? j : j + 1;
          let k = rIdx + 1;
          let hashes = 0;
          while (k < line.length && line[k] === '#') {
            hashes++;
            k++;
          }
          if (line[k] === '"') {
            rustRawHashes = hashes;
            j = k;
            continue;
          }
        }
      }

      // C# raw string literal start (3+ consecutive double quotes)
      if (isSlash && !isRust && ch === '"' && next === '"' && next2 === '"') {
        let run = 0;
        while (j + run < line.length && line[j + run] === '"') run++;
        rawStringQuotes = run;
        j += run - 1;
        continue;
      }

      // C# verbatim string start (@"...", $@"...", @$"...")
      if (isSlash && !isRust) {
        if (ch === '@' && next === '"') {
          inVerbatimString = true;
          j++;
          continue;
        }
        if (
          ((ch === '$' && next === '@') || (ch === '@' && next === '$')) &&
          next2 === '"'
        ) {
          inVerbatimString = true;
          j += 2;
          continue;
        }
      }

      // Python triple-quoted string start
      if (
        isPython &&
        ((ch === '"' && next === '"' && next2 === '"') ||
          (ch === "'" && next === "'" && next2 === "'"))
      ) {
        pythonTriple = ch + ch + ch;
        j += 2;
        continue;
      }

      // C++11 raw string literal start: R"delim( (optional u8/u/U/L prefix)
      if (isCpp && ch === 'R' && next === '"') {
        const prev = j > 0 ? line[j - 1] : '';
        const isPrefixOk =
          !prev ||
          !/[A-Za-z0-9_]/.test(prev) ||
          ((prev === 'u' || prev === 'U' || prev === 'L') &&
            (j < 2 || !/[A-Za-z0-9_]/.test(line[j - 2]))) ||
          (prev === '8' &&
            j >= 2 &&
            line[j - 2] === 'u' &&
            (j < 3 || !/[A-Za-z0-9_]/.test(line[j - 3])));
        if (isPrefixOk) {
          const rawMatch = line.slice(j + 2).match(/^([^()\s\\]{0,16})\(/);
          if (rawMatch) {
            cppRawEnd = `)${rawMatch[1]}"`;
            j += 2 + rawMatch[0].length - 1;
            continue;
          }
        }
      }

      if (ch === "'") {
        if (
          isCpp &&
          j > 0 &&
          j + 1 < line.length &&
          /[0-9A-Fa-f]/.test(line[j - 1]) &&
          /[0-9A-Fa-f]/.test(line[j + 1])
        ) {
          // C++14 numeric digit separator (e.g. 1'000'000 or 0xFF'FF)
          continue;
        }
        if (isRust) {
          // Only treat single quote as char literal when it closes on the same line as a valid Rust char literal.
          // Lifetimes like &'a str, 'static, '_ must NOT enter string mode.
          const rest = line.slice(j);
          const charMatch = rest.match(/^'(?:\\(?:x[0-9A-Fa-f]{2}|u\{[0-9A-Fa-f_]+\}|.)|[^'\\])'/);
          if (charMatch) {
            j += charMatch[0].length - 1;
          }
          continue;
        }
        inSingle = true;
        continue;
      }
      if (ch === '"') {
        inDouble = true;
        continue;
      }

      if (pairs[ch]) {
        stack.push({ ch, line: i + 1 });
      } else if (closers[ch]) {
        if (stack.length === 0) {
          return [
            {
              id: `err-syntax-${path.basename(filePath)}-${i + 1}`,
              rule,
              severity: 'error',
              category: 'syntax',
              line: i + 1,
              message: `Unexpected closing '${ch}' with no matching '${closers[ch]}'.`,
            },
          ];
        }
        const top = stack[stack.length - 1];
        if (top.ch !== closers[ch]) {
          return [
            {
              id: `err-syntax-${path.basename(filePath)}-${i + 1}`,
              rule,
              severity: 'error',
              category: 'syntax',
              line: i + 1,
              message: `Mismatched '${ch}' (expected closing '${pairs[top.ch]}' for '${top.ch}' at L${top.line}).`,
            },
          ];
        }
        stack.pop();
      }
    }

    // Normal single-line quotes reset at EOL in slash/python (not multiline verbatim/raw/triple/PS/Rust)
    if (!isPowerShell) {
      inSingle = false;
      if (!isRust) inDouble = false;
    }
  }

  if (stack.length > 0) {
    const unclosed = stack[stack.length - 1];
    return [
      {
        id: `err-syntax-${path.basename(filePath)}-${unclosed.line}`,
        rule,
        severity: 'error',
        category: 'syntax',
        line: unclosed.line,
        message: `Unclosed '${unclosed.ch}' (missing matching '${pairs[unclosed.ch]}').`,
      },
    ];
  }
  return [];
}

function getDiagTierRank(d) {
  if (d.severity === 'error') return 0; // ERROR
  if (d.category === 'anomaly' || (typeof d.rule === 'string' && d.rule.startsWith('graph/'))) {
    return 1; // GRAPH
  }
  return 2; // LINT
}

function getDiagAstLabel(d) {
  const rank = getDiagTierRank(d);
  if (rank === 0) return 'ERROR';
  if (rank === 1) return 'GRAPH';
  return 'LINT';
}

export function buildAstGraph(
  fnName,
  filePath,
  astSteps,
  lintDiagnostics = [],
  snippetStartLine = 0
) {
  const actionable = lintDiagnostics.filter((d) => d.rule !== 'size/large-module');
  // Prioritize errors -> structural graph anomalies -> style lints
  const orderedDiags = [...actionable].sort(
    (a, b) => getDiagTierRank(a) - getDiagTierRank(b)
  );
  const matchedLintIds = new Set();

  const entryFileLine = snippetStartLine + 1;
  const entryLint = orderedDiags.find((d) => d.line === entryFileLine);
  if (entryLint) matchedLintIds.add(entryLint.id);

  const entryTier = entryLint ? getDiagTierRank(entryLint) : -1;
  const entryId = `ast-${fnName}-entry`;
  const astNodes = [
    {
      id: entryId,
      label: entryTier === 1 ? 'GRAPH' : 'ENTRY',
      detail: `${fnName}()`,
      astType: 'ENTRY',
      position: AST_NODE_POSITIONS[0],
      codeLines: [1, 1],
      status: entryLint
        ? entryTier === 0
          ? 'failing'
          : 'warning'
        : 'healthy',
      description: entryLint
        ? `Entry point parsed from ${path.basename(filePath)}. [${entryLint.rule}: ${entryLint.message}]`
        : `Entry point parsed from ${path.basename(filePath)}.`,
    },
  ];

  // Clone and annotate existing steps that overlap real diagnostics
  const steps = astSteps.slice(0, 4).map((s) => {
    const fileLine = snippetStartLine + s.line;
    const hit = orderedDiags.find(
      (d) => !matchedLintIds.has(d.id) && Math.abs(d.line - fileLine) <= 1
    );
    if (hit) {
      matchedLintIds.add(hit.id);
      const hitRank = getDiagTierRank(hit);
      const shortRule = hit.rule.includes('/') ? hit.rule.split('/').pop() : hit.rule;
      const suffix = ` @L${hit.line}`;
      const maxRuleLen = Math.max(6, 22 - suffix.length);
      return {
        ...s,
        label: hitRank === 0 ? 'ERROR' : hitRank === 1 ? 'GRAPH' : s.label,
        detail:
          hitRank === 0
            ? `${shortRule.slice(0, maxRuleLen)}${suffix}`
            : s.detail,
        status: hitRank === 0 ? 'failing' : 'warning',
        description: `${s.description} [${hit.rule}: ${hit.message}]`,
      };
    }
    return { ...s, status: s.status ?? 'healthy' };
  });

  const getStepRank = (step) => {
    if (step.status === 'failing' || step.label === 'ERROR') return 0;
    if (step.label === 'GRAPH') return 1;
    if (step.status === 'warning' || step.label === 'LINT') return 2;
    return 3; // healthy
  };

  // Inject dedicated ERROR / GRAPH / LINT nodes for unmatched diagnostics inside the snippet range
  for (const d of orderedDiags) {
    if (matchedLintIds.has(d.id)) continue;
    const rawLocalLine = d.line - snippetStartLine;
    const rank = getDiagTierRank(d);
    const localLine =
      rank <= 1 && (rawLocalLine < 1 || rawLocalLine > 300)
        ? 1
        : rawLocalLine;
    if (localLine < 1 || localLine > 300) continue;

    const fullDetail = `${d.rule} @L${d.line}`;
    const shortRule = d.rule.includes('/') ? d.rule.split('/').pop() : d.rule;
    const suffix = ` @L${d.line}`;
    const maxRuleLen = Math.max(6, 22 - suffix.length);
    const detail =
      fullDetail.length <= 22
        ? fullDetail
        : `${shortRule.slice(0, maxRuleLen)}${suffix}`;

    const diagStep = {
      astType: 'VERIFY',
      label: getDiagAstLabel(d),
      detail,
      line: localLine,
      status: rank === 0 ? 'failing' : 'warning',
      description: `L${d.line} [${d.rule}]: ${d.message}`,
    };

    if (steps.length < 4) {
      steps.push(diagStep);
    } else {
      let replaceIdx = -1;
      // Prefer replacing healthy steps first
      for (let i = steps.length - 1; i >= 0; i--) {
        if (getStepRank(steps[i]) === 3) {
          replaceIdx = i;
          break;
        }
      }
      // Errors can preempt anomalies/lints; anomalies can preempt lints
      if (replaceIdx === -1 && rank < 2) {
        for (let i = steps.length - 1; i >= 0; i--) {
          if (getStepRank(steps[i]) > rank) {
            replaceIdx = i;
            break;
          }
        }
      }
      if (replaceIdx >= 0) {
        steps[replaceIdx] = diagStep;
      }
    }
    matchedLintIds.add(d.id);
  }

  steps.sort((a, b) => a.line - b.line);

  for (let i = 0; i < steps.length; i++) {
    const s = steps[i];
    astNodes.push({
      id: `ast-${fnName}-${i + 1}`,
      label: s.label,
      detail: String(s.detail ?? '').slice(0, 22),
      astType: s.astType,
      position: AST_NODE_POSITIONS[i + 1] ?? [1.8, -0.9, 0],
      codeLines: [s.line, s.line],
      status: s.status ?? 'healthy',
      description: s.description,
    });
  }

  const astEdges = [];
  for (let i = 0; i < astNodes.length - 1; i++) {
    astEdges.push({
      id: `ae-${fnName}-${i}`,
      source: astNodes[i].id,
      target: astNodes[i + 1].id,
    });
  }

  return {
    functionName: fnName,
    entryNodeId: entryId,
    nodes: astNodes,
    edges: astEdges,
  };
}

export function buildBaseLintDiagnostics(
  allLines,
  filePath,
  extraChecks = [],
  commentStyle = 'slash'
) {
  const lintDiagnostics = [];
  if (allLines.length > 260) {
    lintDiagnostics.push({
      id: `lint-size-${path.basename(filePath)}`,
      rule: 'size/large-module',
      severity: 'warning',
      line: 1,
      message: `Module has ${allLines.length} lines (threshold: 260). Consider splitting pure logic.`,
    });
  }

  for (let idx = 0; idx < allLines.length; idx++) {
    if (lintDiagnostics.length >= 3) break;
    const lineText = allLines[idx];
    let codeOnlyText = null;
    let matched = false;

    for (const check of extraChecks) {
      const targetText = check.codeOnly
        ? (codeOnlyText ??= stripQuotedAndCommentText(lineText, commentStyle))
        : lineText;
      if (check.regex.test(targetText)) {
        lintDiagnostics.push({
          id: `${check.idPrefix}-${idx}`,
          rule: check.rule,
          severity: check.severity ?? 'warning',
          line: idx + 1,
          message:
            typeof check.message === 'function'
              ? check.message(lineText)
              : check.message,
        });
        matched = true;
        break;
      }
    }

    if (!matched && /\b(TODO|FIXME)\b/.test(lineText)) {
      lintDiagnostics.push({
        id: `lint-todo-${idx}`,
        rule: 'code/todo-comment',
        severity: 'warning',
        line: idx + 1,
        message: lineText.trim().slice(0, 80),
      });
    }
  }

  return lintDiagnostics;
}
