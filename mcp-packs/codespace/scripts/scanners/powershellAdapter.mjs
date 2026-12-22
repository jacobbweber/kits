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

const PS_VALIDATE_SCRIPT = `
$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) { '{}' ; exit 0 }
$paths = @($raw | ConvertFrom-Json)
$out = @{}
$accel = [psobject].Assembly.GetType('System.Management.Automation.TypeAccelerators')::Get
$knownSkip = @('Parameter','CmdletBinding','OutputType','ValidateNotNullOrEmpty','ValidateNotNull','ValidateSet','ValidateRange','ValidatePattern','ValidateScript','ValidateCount','ValidateLength','Alias','AllowNull','AllowEmptyString','AllowEmptyCollection','SupportsWildcards','DscResource','DscProperty','Obsolete')
foreach ($p in $paths) {
  if (-not (Test-Path -LiteralPath $p)) { continue }
  $diags = New-Object System.Collections.Generic.List[object]
  $tokens = $null
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseFile($p, [ref]$tokens, [ref]$errors)
  if ($errors) {
    foreach ($e in $errors) {
      $diags.Add(@{
        rule = 'ps/syntax-error'
        severity = 'error'
        line = [int]$e.Extent.StartLineNumber
        message = [string]$e.Message
      })
    }
  }
  if ($ast) {
    $localTypes = @{}
    $defs = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.TypeDefinitionAst] }, $true)
    foreach ($def in $defs) { $localTypes[$def.Name] = $true }
    $typeConstraints = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.TypeConstraintAst] }, $true)
    foreach ($tc in $typeConstraints) {
      $tn = $tc.TypeName
      if ($tn.IsGeneric) { continue }
      $baseName = $tn.Name
      if ($knownSkip -contains $baseName -or $localTypes.ContainsKey($baseName)) { continue }
      $resolved = $tn.GetReflectionType()
      if ($null -eq $resolved -and -not $accel.ContainsKey($baseName)) {
        $diags.Add(@{
          rule = 'ps/unknown-type'
          severity = 'error'
          line = [int]$tc.Extent.StartLineNumber
          message = "Unable to resolve PowerShell type [$($tn.FullName)]."
        })
      }
    }
  }
  if ($diags.Count -gt 0) {
    $out[$p] = $diags
  }
}
$out | ConvertTo-Json -Depth 5 -Compress
`;

export function batchValidatePowerShellFiles(absPaths) {
  if (!absPaths || absPaths.length === 0) return new Map();
  const inputJson = JSON.stringify(absPaths);
  const shells = ['pwsh', 'powershell'];

  for (const shell of shells) {
    try {
      const stdout = execFileSync(
        shell,
        ['-NoProfile', '-NonInteractive', '-Command', PS_VALIDATE_SCRIPT],
        {
          input: inputJson,
          encoding: 'utf8',
          timeout: 5000,
          stdio: ['pipe', 'pipe', 'ignore'],
        }
      );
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
            id: `err-${item.rule.replace(/[^a-z0-9]/gi, '-')}-${path.basename(rawPath)}-${item.line}-${idx}`,
            rule: String(item.rule || 'ps/syntax-error'),
            severity: 'error',
            line: Math.max(1, Number(item.line) || 1),
            message: String(item.message || 'PowerShell parse error.'),
          }))
        );
      }
      return map;
    } catch {
      // Try next shell or fall back to pure-JS bracket balance check
    }
  }

  return null;
}

export const POWERSHELL_EXTS = new Set(['.ps1', '.psm1']);

function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

const BOILERPLATE_CMDLETS = new Set([
  'set-strictmode',
  'write-verbose',
  'write-debug',
  'join-path',
  'test-path',
]);

function extractParamBlock(lines, searchStart = 0) {
  const params = [];
  let startIdx = -1;
  const searchEnd = Math.min(lines.length, searchStart + 60);
  for (let i = Math.max(0, searchStart); i < searchEnd; i++) {
    if (/^\s*param\s*\(/i.test(lines[i])) {
      startIdx = i;
      break;
    }
  }
  if (startIdx === -1) return { snippet: '', params, endLine: -1 };

  let depth = 0;
  let endLine = startIdx;
  const blockLines = [];
  for (let i = startIdx; i < Math.min(lines.length, startIdx + 60); i++) {
    const line = lines[i];
    blockLines.push(line);
    depth += (line.match(/\(/g) || []).length;
    depth -= (line.match(/\)/g) || []).length;
    endLine = i;

    const paramMatch = line.match(/(?:\[([A-Za-z_][\w.[\]]*)\]\s*)?\$([A-Za-z_]\w*)/);
    if (paramMatch) {
      const name = `$${paramMatch[2]}`;
      if (!params.includes(name) && params.length < 10) {
        params.push(paramMatch[1] ? `[${paramMatch[1]}]${name}` : name);
      }
    }

    if (depth <= 0 && blockLines.length > 0) break;
  }

  // Truncate only on clean newline boundaries up to 900 chars
  const kept = [];
  let totalLen = 0;
  for (const l of blockLines) {
    const addLen = l.length + (kept.length > 0 ? 1 : 0);
    if (kept.length > 0 && totalLen + addLen > 900) break;
    kept.push(l);
    totalLen += addLen;
  }

  return {
    snippet: kept.join('\n'),
    params,
    endLine,
  };
}

export function classifyPowerShellKind(relPosix, extracted) {
  const lower = toPosix(relPosix).toLowerCase();
  const types = extracted.meta?.types ?? [];
  if (
    lower.endsWith('.psm1') ||
    lower.startsWith('controllers/') ||
    lower.includes('/controllers/') ||
    lower.includes('types/') ||
    lower.includes('contracts/') ||
    lower.includes('schema/') ||
    (types.length > 0 && extracted.fnCount === 0)
  ) {
    return 'contract';
  }
  if (
    lower.includes('data/') ||
    lower.includes('models/') ||
    lower.includes('config/')
  ) {
    return 'data_model';
  }
  if (
    lower.includes('agent') ||
    lower.includes('worker') ||
    lower.includes('job') ||
    lower.includes('monitor')
  ) {
    return 'agent_worker';
  }
  return 'logic_core';
}

export function extractPowerShellModule(absPath, content, externalErrors = null) {
  const isModuleFile = path.extname(absPath).toLowerCase() === '.psm1';
  const allLines = content.split(/\r?\n/);
  const imports = [];
  const rawDepRefs = [];
  const pathVars = new Map();
  const functions = [];
  const types = [];
  const explicitExports = [];
  let hasDynamicDirLoad = false;

  const isRelModuleSpec = (spec) =>
    spec.startsWith('.') || /[\\/]/.test(spec) || /\.(?:ps1|psm1|psd1)$/i.test(spec);

  for (let idx = 0; idx < allLines.length; idx++) {
    const line = allLines[idx];
    const trimmed = line.trim();
    if (!trimmed) continue;

    // #Requires -Modules Foo, Bar
    const reqMatch = trimmed.match(/^#Requires\s+-Modules\s+([^\r\n]+)/i);
    if (reqMatch) {
      for (const part of reqMatch[1].split(',')) {
        const clean = part.trim().replace(/["'@{}]/g, '').split(/\s+/)[0];
        if (clean) {
          imports.push(clean);
          rawDepRefs.push({
            kind: 'module',
            spec: clean,
            line: idx + 1,
            isRelativePath: isRelModuleSpec(clean),
          });
        }
      }
      continue;
    }

    if (trimmed.startsWith('#')) continue;

    // Variable-assigned Join-Path from $PSScriptRoot
    const joinNamed = trimmed.match(
      /^\$([A-Za-z_]\w*)\s*=\s*Join-Path\s+-Path\s+\$PSScriptRoot\s+-ChildPath\s+["']([^"']+)["']/i
    );
    const joinPos = trimmed.match(
      /^\$([A-Za-z_]\w*)\s*=\s*Join-Path\s+(?:\$PSScriptRoot|"\$PSScriptRoot")\s+["']([^"']+)["']/i
    );
    const joinMatch = joinNamed ?? joinPos;
    if (joinMatch) {
      pathVars.set(joinMatch[1].toLowerCase(), joinMatch[2].trim());
    }

    // Track dynamic .psm1 folder dot-sourcing (Get-ChildItem + . $file)
    if (
      isModuleFile &&
      (/\bGet-ChildItem\b/i.test(trimmed) || /^\.\s+\$(?:file|_\.FullName)\b/i.test(trimmed))
    ) {
      hasDynamicDirLoad = true;
    }

    // using module ...
    const usingMod = trimmed.match(/^using\s+module\s+["']?([^"';]+)["']?/i);
    if (usingMod) {
      const spec = usingMod[1].trim();
      imports.push(spec);
      rawDepRefs.push({
        kind: 'module',
        spec,
        line: idx + 1,
        isRelativePath: isRelModuleSpec(spec),
      });
      continue;
    }

    // Import-Module (Join-Path [-Path] $PSScriptRoot [-ChildPath] '...')
    const importModJoin = trimmed.match(
      /\bImport-Module\s+(?:-Name\s+)?\(\s*Join-Path\s+(?:-Path\s+)?(?:\$PSScriptRoot|"\$PSScriptRoot")\s+(?:-ChildPath\s+)?["']([^"']+)["']\s*\)/i
    );
    if (importModJoin) {
      const spec = importModJoin[1].trim();
      imports.push(spec);
      rawDepRefs.push({
        kind: 'module',
        spec,
        line: idx + 1,
        isRelativePath: true,
      });
    } else {
      // Import-Module ... (supports literal or $var backed by Join-Path; ignore '(' expressions)
      const importMod = trimmed.match(
        /\bImport-Module\s+(?:-Name\s+)?["']?([^\s"';,]+)["']?/i
      );
      if (importMod) {
        const rawSpec = importMod[1].trim();
        if (rawSpec.startsWith('$')) {
          const mapped = pathVars.get(rawSpec.slice(1).toLowerCase());
          if (mapped) {
            imports.push(mapped);
            rawDepRefs.push({
              kind: 'module',
              spec: mapped,
              line: idx + 1,
              isRelativePath: isRelModuleSpec(mapped),
            });
          }
        } else if (!rawSpec.startsWith('(')) {
          imports.push(rawSpec);
          rawDepRefs.push({
            kind: 'module',
            spec: rawSpec,
            line: idx + 1,
            isRelativePath: isRelModuleSpec(rawSpec),
          });
        }
      }
    }

    // Dot-sourcing: . "$PSScriptRoot\foo.ps1", . (Join-Path $PSScriptRoot 'foo.ps1'), . ./foo.ps1, . $var
    const dotJoin = trimmed.match(
      /^\.\s+\(?\s*Join-Path\s+(?:-Path\s+)?(?:\$PSScriptRoot|"\$PSScriptRoot")\s+(?:-ChildPath\s+)?["']([^"']+)["']\s*\)?/i
    );
    const dotPsScriptRoot = trimmed.match(
      /^\.\s+["']?\$PSScriptRoot[\\/]([^"';\s]+)["']?/i
    );
    const dotQuoted = trimmed.match(/^\.\s+["']([^"']+\.psm?1)["']/i);
    const dotRel = trimmed.match(/^\.\s+(\.[\\/][^\s;"']+)/);
    const dotVar = trimmed.match(/^\.\s+\$([A-Za-z_]\w*)\b/);

    let dotSpec =
      dotJoin?.[1] ?? dotPsScriptRoot?.[1] ?? dotQuoted?.[1] ?? dotRel?.[1] ?? null;
    if (!dotSpec && dotVar) {
      dotSpec = pathVars.get(dotVar[1].toLowerCase()) ?? null;
    }
    if (dotSpec) {
      imports.push(dotSpec);
      rawDepRefs.push({
        kind: 'dot',
        spec: dotSpec,
        line: idx + 1,
        isRelativePath: true,
      });
      continue;
    }

    // Call operator invocation via Join-Path, $PSScriptRoot, relative path, or $var
    const callJoinRe = /&\s+\(\s*Join-Path\s+(?:-Path\s+)?(?:\$PSScriptRoot|"\$PSScriptRoot")\s+(?:-ChildPath\s+)?["']([^"']+)["']\s*\)/gi;
    let callJoinMatch;
    let matchedCallJoin = false;
    while ((callJoinMatch = callJoinRe.exec(trimmed)) !== null) {
      const spec = callJoinMatch[1].trim();
      imports.push(spec);
      rawDepRefs.push({
        kind: 'dot',
        spec,
        line: idx + 1,
        isRelativePath: true,
      });
      matchedCallJoin = true;
    }
    if (!matchedCallJoin) {
      const callPsRoot = trimmed.match(/&\s+["']?\$PSScriptRoot[\\/]([^"';\s]+)["']?/i);
      const callRel = trimmed.match(/&\s+["']?(\.[\\/][^"';\s]+\.ps1)["']?/i);
      const callVar = trimmed.match(/(?:^|=\s*)&\s+\$([A-Za-z_]\w*)\b/);
      const callSpec =
        callPsRoot?.[1] ??
        callRel?.[1] ??
        (callVar ? pathVars.get(callVar[1].toLowerCase()) ?? null : null);
      if (callSpec) {
        imports.push(callSpec);
        rawDepRefs.push({
          kind: 'dot',
          spec: callSpec,
          line: idx + 1,
          isRelativePath: true,
        });
      }
    }

    // Detect `dotnet run --project <path>` cross-language CLI references
    const dotnetProjMatch = trimmed.match(
      /\bdotnet\s+(?:run|build|test)\s+[^|;&]*?(?:--project\s+)?["']?([^"'\s;]+\.csproj)["']?/i
    );
    if (dotnetProjMatch) {
      rawDepRefs.push({
        kind: 'dotnet-project',
        spec: dotnetProjMatch[1].trim(),
        line: idx + 1,
        isRelativePath: true,
      });
    }

    // function / filter declaration
    const fnMatch = trimmed.match(
      /^(?:function|filter)\s+(?:(?:global|script|local|private):)?([A-Za-z_][\w-]*)/i
    );
    if (fnMatch) {
      functions.push({ name: fnMatch[1], line: idx });
      continue;
    }

    // class / enum declaration
    const typeMatch = trimmed.match(/^(class|enum)\s+([A-Za-z_]\w*)/i);
    if (typeMatch) {
      types.push({ kind: typeMatch[1].toLowerCase(), name: typeMatch[2], line: idx });
      continue;
    }

    // Export-ModuleMember -Function Foo, Bar (ignore dynamic $var tokens)
    const exportMatch = trimmed.match(
      /\bExport-ModuleMember\s+.*?-Function\s+([^\r\n|;]+)/i
    );
    if (exportMatch) {
      for (const item of exportMatch[1].split(',')) {
        const clean = item.trim().replace(/^["']|["']$/g, '');
        if (clean && clean !== '*' && !clean.startsWith('$')) {
          explicitExports.push(clean);
        }
      }
    }
  }

  // Dynamic .psm1 folder dot-sourcing: emit dir refs for Join-Path folder variables
  if (isModuleFile && hasDynamicDirLoad) {
    for (const rel of pathVars.values()) {
      if (!/\.[a-z0-9]+$/i.test(rel)) {
        rawDepRefs.push({
          kind: 'dir',
          spec: rel,
          line: 1,
          isRelativePath: true,
        });
      }
    }
  }

  const baseStem = path.basename(absPath, path.extname(absPath));
  const exportedNames =
    explicitExports.length > 0
      ? Array.from(new Set(explicitExports))
      : Array.from(
          new Set([
            ...functions.map((f) => f.name),
            ...types.map((t) => t.name),
            ...(isModuleFile && functions.length === 0 && types.length === 0
              ? [baseStem]
              : []),
          ])
        );

  const fileStemLower = baseStem.toLowerCase();
  const focalFn =
    functions.find((f) => f.name.toLowerCase() === fileStemLower) ??
    functions[0] ??
    null;

  let paramInfo = extractParamBlock(allLines, focalFn ? focalFn.line : 0);
  if (!paramInfo.snippet && focalFn && focalFn.line > 0) {
    paramInfo = extractParamBlock(allLines, 0);
  }
  const interfaces = [];
  if (paramInfo.params.length > 0 || paramInfo.snippet) {
    interfaces.push({
      name: `${baseStem}Params`,
      snippet: paramInfo.snippet,
      members: paramInfo.params,
    });
  }
  for (const t of types.slice(0, 2)) {
    interfaces.push({
      name: t.name,
      snippet: allLines
        .slice(t.line, Math.min(allLines.length, t.line + 10))
        .join('\n')
        .slice(0, 420),
      members: [],
    });
  }

  const syntaxErrors = Array.isArray(externalErrors)
    ? externalErrors
    : findBalancedBracketError(allLines, absPath, 'ps/syntax-error', 'powershell');

  const lintDiagnostics = [
    ...syntaxErrors.slice(0, 5),
    ...buildBaseLintDiagnostics(allLines, absPath, [
      {
        idPrefix: 'lint-ps-iex',
        rule: 'ps/invoke-expression',
        regex: /\b(?:Invoke-Expression|iex)\b/i,
        message: 'Invoke-Expression (iex) introduces command injection risk.',
      },
      {
        idPrefix: 'lint-ps-plain',
        rule: 'ps/plain-secret',
        regex: /-AsPlainText\b/i,
        message: '-AsPlainText exposes sensitive secrets in memory.',
      },
    ]),
  ];

  const snippetStartLine = focalFn
    ? focalFn.line
    : types[0]
      ? types[0].line
      : 0;
  const astBodyStart =
    paramInfo.endLine >= snippetStartLine ? paramInfo.endLine + 1 : snippetStartLine;
  const maxSnippetLines = astBodyStart - snippetStartLine > 35 ? 110 : 64;
  const { snippetLines, sliceStart, sourceCode } = buildSnippet(
    allLines,
    snippetStartLine,
    maxSnippetLines,
    lintDiagnostics
  );
  const fnName = focalFn?.name ?? types[0]?.name ?? baseStem;

  const astStartOffset = Math.max(0, astBodyStart - snippetStartLine);
  const astSteps = [];
  const boilerplateCalls = [];
  for (let i = astStartOffset; i < snippetLines.length && astSteps.length < 4; i++) {
    const trimmed = snippetLines[i].trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const localLine = i + 1;

    if (/^(?:if|elseif)\s*\((.+)\)/i.test(trimmed)) {
      const cond = trimmed.match(/^(?:if|elseif)\s*\((.+)\)/i)?.[1] ?? trimmed;
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: `(${cond.replace(/\s+/g, ' ')})`,
        line: localLine,
        description: 'Conditional branch discovered in PowerShell script.',
      });
    } else if (/^switch\b/i.test(trimmed)) {
      astSteps.push({
        astType: 'IF',
        label: 'IF',
        detail: trimmed.replace(/\s+/g, ' '),
        line: localLine,
        description: 'Switch statement discovered in PowerShell script.',
      });
    } else if (
      /\b(?:ForEach-Object|Where-Object|Select-Object)\b/i.test(trimmed) ||
      /^foreach\s*\(/i.test(trimmed)
    ) {
      const op =
        trimmed.match(/\b(ForEach-Object|Where-Object|Select-Object)\b/i)?.[1] ??
        'foreach';
      astSteps.push({
        astType: 'MAP',
        label: 'MAP',
        detail: `(${op})`,
        line: localLine,
        description: `Pipeline transform or loop (${op}) in PowerShell.`,
      });
    } else if (/^(?:return|throw)\b/i.test(trimmed)) {
      astSteps.push({
        astType: 'RETURN',
        label: 'RETURN',
        detail: trimmed.replace(/\s+/g, ' '),
        line: localLine,
        description: 'Returns output or throws terminating error in PowerShell.',
      });
    } else if (
      i > 0 &&
      !/^function\b/i.test(trimmed) &&
      /\b([A-Z][a-z]+-[A-Z][A-Za-z0-9]+)\b/.test(trimmed)
    ) {
      const cmdlet = trimmed.match(/\b([A-Z][a-z]+-[A-Z][A-Za-z0-9]+)\b/)?.[1];
      if (cmdlet) {
        const step = {
          astType: 'VERIFY',
          label: 'CALL',
          detail: `(${cmdlet})`,
          line: localLine,
          description: `Invokes ${cmdlet} inside PowerShell execution flow.`,
        };
        if (BOILERPLATE_CMDLETS.has(cmdlet.toLowerCase())) {
          boilerplateCalls.push(step);
        } else {
          astSteps.push(step);
        }
      }
    }
  }
  // Only backfill with boilerplate cmdlets if fewer than 4 domain steps were found
  for (const bp of boilerplateCalls) {
    if (astSteps.length >= 4) break;
    astSteps.push(bp);
  }
  astSteps.sort((a, b) => a.line - b.line);

  const contractTs =
    interfaces.length > 0
      ? interfaces
          .slice(0, 2)
          .map((i) => i.snippet)
          .join('\n\n')
      : isModuleFile && explicitExports.length === 0 && functions.length === 0
        ? `# Module loader: ${path.basename(absPath)}\n# Dynamically dot-sources module subdirectories`
        : `# Exported PowerShell symbols from ${path.basename(absPath)}\n${exportedNames.map((n) => `function ${n} {}`).join('\n')}`;

  const contractJson = {
    $id: `codespace://local/${toPosix(path.basename(absPath))}`,
    language: 'powershell',
    lines: allLines.length,
    snippetStartLine: sliceStart + 1,
    exports: exportedNames.slice(0, 10),
    interfaces: interfaces.map((i) => ({ name: i.name, members: i.members })),
    importsCount: imports.length,
  };

  return {
    language: 'powershell',
    imports,
    exportedNames,
    interfaces,
    fnCount: functions.length,
    typeOnlyCount: types.length,
    fnName,
    lineCount: allLines.length,
    sourceCode: sourceCode || '# Empty PowerShell file',
    contractTs,
    contractJson,
    lintDiagnostics,
    ast: buildAstGraph(fnName, absPath, astSteps, lintDiagnostics, sliceStart),
    macroProtocol: 'PS Module',
    mesoProtocol: 'Dot-Source',
    meta: {
      rawDepRefs,
      types,
      sliceStart,
      astSteps,
      snippetStartLine,
    },
  };
}

export function resolvePowerShellImports(info, allInfos, knownFilesSet) {
  const knownLowerMap = new Map();
  for (const norm of knownFilesSet) {
    knownLowerMap.set(norm.toLowerCase(), norm);
  }

  const psInfos = allInfos.filter((item) => item.language === 'powershell');
  const byStem = new Map();
  for (const item of psInfos) {
    const stem = path.basename(item.absPath, path.extname(item.absPath)).toLowerCase();
    if (!byStem.has(stem)) byStem.set(stem, []);
    byStem.get(stem).push(item);
  }

  const targetMap = new Map(); // norm -> isWildcard (false wins over true)
  const addTarget = (norm, isWildcard = false) => {
    if (!norm || norm === info.norm) return;
    if (!targetMap.has(norm) || !isWildcard) {
      targetMap.set(norm, isWildcard);
    }
  };
  const unresolvedRelative = [];

  const getCandidates = (baseDir, relSpec) => {
    const cleaned = relSpec.replace(/\\/g, path.sep).replace(/^\$PSScriptRoot[\\/]?/i, '');
    const candidateBase = path.resolve(baseDir, cleaned);
    const candidates = [
      candidateBase,
      `${candidateBase}.ps1`,
      `${candidateBase}.psm1`,
    ];
    if (/\.psd1$/i.test(candidateBase)) {
      candidates.push(candidateBase.replace(/\.psd1$/i, '.psm1'));
    }
    return candidates;
  };

  const tryPath = (baseDir, relSpec) => {
    const candidates = getCandidates(baseDir, relSpec);
    for (const c of candidates) {
      const hit = knownLowerMap.get(toPosix(path.resolve(c)).toLowerCase());
      if (hit && hit !== info.norm) return hit;
    }
    return null;
  };

  const existsOnDisk = (baseDir, relSpec) => {
    const candidates = getCandidates(baseDir, relSpec);
    return candidates.some((c) => fs.existsSync(c));
  };

  for (const ref of info.meta?.rawDepRefs ?? []) {
    if (ref.kind === 'dotnet-project') {
      continue; // Handled at Macro level in scan-repo.mjs
    }
    if (ref.kind === 'dir') {
      const dirAbs = toPosix(
        path.resolve(path.dirname(info.absPath), ref.spec.replace(/\\/g, path.sep))
      ).toLowerCase();
      for (const peer of psInfos) {
        if (peer.norm === info.norm) continue;
        if (!peer.absPath.toLowerCase().endsWith('.ps1')) continue;
        const peerDir = toPosix(path.dirname(peer.absPath)).toLowerCase();
        if (peerDir === dirAbs) {
          addTarget(peer.norm, true);
        }
      }
      continue;
    }
    const spec = ref.spec;
    const hit = tryPath(path.dirname(info.absPath), spec);
    if (hit) {
      addTarget(hit, false);
      continue;
    }
    if (ref.isRelativePath) {
      if (!existsOnDisk(path.dirname(info.absPath), spec)) {
        unresolvedRelative.push({ spec, line: ref.line || 1 });
      }
      continue;
    }
    const stem = path.basename(spec, path.extname(spec)).toLowerCase();
    const matches = byStem.get(stem) ?? [];
    for (const m of matches) {
      if (m.norm !== info.norm) addTarget(m.norm, false);
    }
  }

  // Direct Verb-Noun calls to exported functions from sibling PowerShell files
  const content = info.rawContent || '';
  for (const peer of psInfos) {
    if (peer.norm === info.norm) continue;
    const callsPeerFn = peer.exportedNames.some((fnName) => {
      if (!fnName.includes('-')) return false;
      return new RegExp(`\\b${escapeRegExp(fnName)}\\b`, 'i').test(content);
    });
    if (callsPeerFn) {
      addTarget(peer.norm, false);
    }
  }

  return {
    targets: Array.from(targetMap.entries()).map(([norm, isWildcard]) => ({
      norm,
      isWildcard,
    })),
    unresolvedRelative,
  };
}
