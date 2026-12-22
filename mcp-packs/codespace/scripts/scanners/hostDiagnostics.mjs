import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { toPosix } from './shared.mjs';
import { batchValidatePowerShellFiles } from './powershellAdapter.mjs';
import { batchValidatePythonFiles } from './pythonAdapter.mjs';

const SUPPORTED_TOOLS = ['dotnet', 'tsc', 'pwsh', 'pssa', 'python', 'ruff'];

function normalizeFileKey(rawPath, repoRoot) {
  const cleaned = String(rawPath || '').trim().replace(/^["']|["']$/g, '');
  if (!cleaned) return '';
  const abs = path.isAbsolute(cleaned)
    ? cleaned
    : path.resolve(repoRoot || process.cwd(), cleaned);
  return toPosix(path.resolve(abs)).toLowerCase();
}

export function parseDotnetBuildOutput(stdout, repoRoot) {
  const out = [];
  const lineRe =
    /^\s*(.+?)\((\d+)(?:,\d+)?\)\s*:\s*(error|warning)\s+([A-Z]+\d+)\s*:\s*(.+?)(?:\s+\[[^\]]+\])?\s*$/;
  const lines = String(stdout || '').split(/\r?\n/);

  lines.forEach((lineText, idx) => {
    const m = lineText.match(lineRe);
    if (!m) return;
    const rawFile = m[1].trim();
    const lineNum = Math.max(1, Number(m[2]) || 1);
    const severity = m[3].toLowerCase() === 'error' ? 'error' : 'warning';
    const code = m[4].trim();
    const message = m[5].trim();
    const fileKey = normalizeFileKey(rawFile, repoRoot);
    if (!fileKey) return;
    out.push({
      fileKey,
      diagnostic: {
        id: `tool-dotnet-${code}-${path.basename(rawFile)}-${lineNum}-${idx}`,
        rule: `dotnet/${code}`,
        severity,
        category: 'tool',
        line: lineNum,
        message,
      },
    });
  });

  return out;
}

export function parseTscOutput(stdout, repoRoot) {
  const out = [];
  const lineRe =
    /^\s*(.+?)\((\d+),(\d+)\)\s*:\s*(error|warning)\s+(TS\d+)\s*:\s*(.+)$/;
  const lines = String(stdout || '').split(/\r?\n/);

  lines.forEach((lineText, idx) => {
    const m = lineText.match(lineRe);
    if (!m) return;
    const rawFile = m[1].trim();
    const lineNum = Math.max(1, Number(m[2]) || 1);
    const severity = m[4].toLowerCase() === 'error' ? 'error' : 'warning';
    const code = m[5].trim();
    const message = m[6].trim();
    const fileKey = normalizeFileKey(rawFile, repoRoot);
    if (!fileKey) return;
    out.push({
      fileKey,
      diagnostic: {
        id: `tool-tsc-${code}-${path.basename(rawFile)}-${lineNum}-${idx}`,
        rule: `tsc/${code}`,
        severity,
        category: 'tool',
        line: lineNum,
        message,
      },
    });
  });

  return out;
}

export function parsePwshParserOutput(stdout) {
  const out = [];
  const trimmed = String(stdout || '').trim();
  if (!trimmed) return out;
  let parsed;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return out;
  }
  if (!parsed || typeof parsed !== 'object') return out;

  for (const [rawPath, list] of Object.entries(parsed)) {
    if (!Array.isArray(list)) continue;
    const fileKey = toPosix(path.resolve(rawPath)).toLowerCase();
    list.forEach((item, idx) => {
      const rule = String(item?.rule || 'ps/syntax-error');
      const lineNum = Math.max(1, Number(item?.line) || 1);
      const message = String(item?.message || 'PowerShell parse error.');
      out.push({
        fileKey,
        diagnostic: {
          id: `tool-${rule.replace(/[^a-z0-9]/gi, '-')}-${path.basename(rawPath)}-${lineNum}-${idx}`,
          rule,
          severity: 'error',
          category: 'tool',
          line: lineNum,
          message,
        },
      });
    });
  }
  return out;
}

export function parsePsScriptAnalyzerOutput(stdout) {
  const out = [];
  const trimmed = String(stdout || '').trim();
  if (!trimmed) return out;
  let parsed;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return out;
  }
  const items = Array.isArray(parsed) ? parsed : [parsed];
  items.forEach((item, idx) => {
    if (!item || typeof item !== 'object') return;
    const rawPath = item.ScriptPath || item.scriptPath;
    if (!rawPath) return;
    const ruleName = String(item.RuleName || item.ruleName || 'Warning');
    const rawSeverity = String(item.Severity || item.severity || 'Warning').toLowerCase();
    const severity =
      rawSeverity === 'error' || rawSeverity === 'parseerror' ? 'error' : 'warning';
    const lineNum = Math.max(1, Number(item.Line || item.line) || 1);
    const message = String(item.Message || item.message || 'PSScriptAnalyzer finding.');
    const fileKey = toPosix(path.resolve(String(rawPath))).toLowerCase();
    out.push({
      fileKey,
      diagnostic: {
        id: `tool-pssa-${ruleName}-${path.basename(String(rawPath))}-${lineNum}-${idx}`,
        rule: `pssa/${ruleName}`,
        severity,
        category: 'tool',
        line: lineNum,
        message,
      },
    });
  });

  return out;
}

export function parseRuffOutput(stdout, repoRoot) {
  const out = [];
  const trimmed = String(stdout || '').trim();
  if (!trimmed) return out;
  let parsed;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    return out;
  }
  if (!Array.isArray(parsed)) return out;

  parsed.forEach((item, idx) => {
    if (!item || typeof item !== 'object') return;
    const rawFile = item.filename;
    if (!rawFile) return;
    const code = item.code ? String(item.code) : '';
    const severity = !code || /^E9/.test(code) ? 'error' : 'warning';
    const lineNum = Math.max(1, Number(item.location?.row) || 1);
    const message = String(item.message || 'Ruff finding.');
    const fileKey = normalizeFileKey(rawFile, repoRoot);
    if (!fileKey) return;
    out.push({
      fileKey,
      diagnostic: {
        id: `tool-ruff-${code || 'syntax'}-${path.basename(String(rawFile))}-${lineNum}-${idx}`,
        rule: `ruff/${code || 'syntax'}`,
        severity,
        category: 'tool',
        line: lineNum,
        message,
      },
    });
  });

  return out;
}

function findTsconfigTarget(targetDir, ignoreDirs = new Set()) {
  const rootCfg = path.join(targetDir, 'tsconfig.json');
  if (fs.existsSync(rootCfg)) return rootCfg;
  const lowerIgnores = new Set(Array.from(ignoreDirs, (d) => String(d).toLowerCase()));
  try {
    for (const entry of fs.readdirSync(targetDir, { withFileTypes: true })) {
      if (!entry.isDirectory()) continue;
      if (lowerIgnores.has(entry.name.toLowerCase())) continue;
      const nested = path.join(targetDir, entry.name, 'tsconfig.json');
      if (fs.existsSync(nested)) return nested;
    }
  } catch {
    return null;
  }
  return null;
}

function findPythonRunner() {
  const candidates = [
    ['python', ['-B', '--version']],
    ['python3', ['-B', '--version']],
    ['py', ['-3', '-B', '--version']],
  ];
  for (const [cmd, args] of candidates) {
    if (canExec(cmd, args)) return cmd;
  }
  return null;
}

function canExec(cmd, args, timeout = 3000) {
  try {
    execFileSync(cmd, args, {
      encoding: 'utf8',
      timeout,
      stdio: ['ignore', 'pipe', 'ignore'],
      windowsHide: true,
    });
    return true;
  } catch {
    return false;
  }
}

function findDotnetTarget(targetDir, ignoreDirs = new Set()) {
  const lowerIgnores = new Set(Array.from(ignoreDirs, (d) => String(d).toLowerCase()));
  const slns = [];
  const csprojs = [];

  function visit(dir, depth) {
    if (depth > 4) return;
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (entry.isDirectory()) {
        if (!lowerIgnores.has(entry.name.toLowerCase())) {
          visit(path.join(dir, entry.name), depth + 1);
        }
        continue;
      }
      const lower = entry.name.toLowerCase();
      if (lower.endsWith('.slnx') || lower.endsWith('.sln')) {
        slns.push(path.join(dir, entry.name));
      } else if (lower.endsWith('.csproj')) {
        csprojs.push(path.join(dir, entry.name));
      }
    }
  }

  visit(targetDir, 0);
  slns.sort((a, b) => a.length - b.length);
  csprojs.sort((a, b) => a.length - b.length);
  return slns[0] ?? csprojs[0] ?? null;
}

function findPowerShellShell() {
  for (const sh of ['pwsh', 'powershell']) {
    if (canExec(sh, ['-NoProfile', '-NonInteractive', '-Command', '$PSVersionTable.PSVersion.ToString()'])) {
      return sh;
    }
  }
  return null;
}

function hasPsScriptAnalyzer(shell) {
  if (!shell) return false;
  try {
    const out = execFileSync(
      shell,
      [
        '-NoProfile',
        '-NonInteractive',
        '-Command',
        'if (Get-Module -ListAvailable -Name PSScriptAnalyzer) { "YES" } else { "NO" }',
      ],
      {
        encoding: 'utf8',
        timeout: 4000,
        stdio: ['ignore', 'pipe', 'ignore'],
        windowsHide: true,
      }
    );
    return out.trim() === 'YES';
  } catch {
    return false;
  }
}

export function detectInstalledHostTools(targetDir, ignoreDirs = new Set()) {
  const dotnetTarget = findDotnetTarget(targetDir, ignoreDirs);
  const tsconfigPath = findTsconfigTarget(targetDir, ignoreDirs);
  const tsconfigDir = tsconfigPath ? path.dirname(tsconfigPath) : targetDir;
  const localTscCandidates = [
    path.join(tsconfigDir, 'node_modules', 'typescript', 'bin', 'tsc'),
    path.join(targetDir, 'node_modules', 'typescript', 'bin', 'tsc'),
  ];
  const localTsc = localTscCandidates.find((p) => fs.existsSync(p)) ?? null;
  const psShell = findPowerShellShell();
  const pyRunner = findPythonRunner();
  const hasRuff = canExec('ruff', ['--version']);

  return {
    dotnet: Boolean(dotnetTarget) && canExec('dotnet', ['--version']),
    tsc: Boolean(tsconfigPath) && (Boolean(localTsc) || canExec('tsc', ['--version'])),
    pwsh: Boolean(psShell),
    pssa: hasPsScriptAnalyzer(psShell),
    python: Boolean(pyRunner),
    ruff: hasRuff,
    _meta: {
      dotnetTarget,
      tsconfigPath,
      tsconfigDir,
      localTsc,
      psShell,
      pyRunner,
    },
  };
}

function runCommandAllowFail(cmd, args, cwd, timeout, input) {
  try {
    return execFileSync(cmd, args, {
      cwd,
      input,
      encoding: 'utf8',
      timeout,
      maxBuffer: 16 * 1024 * 1024,
      shell: false,
      windowsHide: true,
      stdio: [input !== undefined ? 'pipe' : 'ignore', 'pipe', 'pipe'],
    });
  } catch (err) {
    // Compilers exit non-zero when emitting diagnostics; stdout/stderr still hold valid output
    const stdout = typeof err?.stdout === 'string' ? err.stdout : err?.stdout?.toString?.('utf8') ?? '';
    const stderr = typeof err?.stderr === 'string' ? err.stderr : err?.stderr?.toString?.('utf8') ?? '';
    return `${stdout}\n${stderr}`;
  }
}

const PSSA_SCRIPT = `
$raw = [Console]::In.ReadToEnd()
if ([string]::IsNullOrWhiteSpace($raw)) { '[]' ; exit 0 }
$paths = @($raw | ConvertFrom-Json)
$results = foreach ($p in $paths) {
  if (Test-Path -LiteralPath $p) {
    Invoke-ScriptAnalyzer -Path $p -Severity Error,Warning
  }
}
$arr = @($results | Where-Object { $_ -ne $null } | Select-Object ScriptPath,Line,RuleName,Severity,Message)
if ($arr.Count -eq 0) { '[]' } else { $arr | ConvertTo-Json -Depth 4 -Compress }
`;

export function collectHostToolDiagnostics(targetDir, parsedByPath, options = {}) {
  const requestedRaw = options.hostTools;
  if (!requestedRaw) {
    return {
      diagnosticsByNorm: new Map(),
      summary: { enabled: false, toolsRun: [], toolsSkipped: [], totalAdded: 0 },
    };
  }

  const requested = Array.isArray(requestedRaw)
    ? requestedRaw.map((t) => String(t).trim().toLowerCase()).filter((t) => SUPPORTED_TOOLS.includes(t))
    : SUPPORTED_TOOLS;

  const ignoreDirs = options.ignoreDirs ?? new Set();
  const avail = detectInstalledHostTools(targetDir, ignoreDirs);
  const diagnosticsByNorm = new Map();
  const toolsRun = [];
  const toolsSkipped = [];
  let totalAdded = 0;

  const append = (entries) => {
    for (const { fileKey, diagnostic } of entries) {
      if (!fileKey) continue;
      if (!diagnosticsByNorm.has(fileKey)) diagnosticsByNorm.set(fileKey, []);
      diagnosticsByNorm.get(fileKey).push(diagnostic);
      totalAdded++;
    }
  };

  const allInfos = Array.from(parsedByPath.values());
  const psFiles = allInfos
    .filter((i) => i.language === 'powershell')
    .map((i) => i.absPath);
  const pyFiles = allInfos
    .filter((i) => i.language === 'python')
    .map((i) => i.absPath);
  const hasTsFiles = allInfos.some((i) => i.language === 'typescript');
  const hasCsFiles = allInfos.some((i) => i.language === 'csharp');

  for (const tool of requested) {
    if (tool === 'dotnet') {
      if (!hasCsFiles || !avail.dotnet || !avail._meta.dotnetTarget) {
        toolsSkipped.push(tool);
        continue;
      }
      const targetProj = avail._meta.dotnetTarget;
      const projDir = path.dirname(targetProj);
      const output = runCommandAllowFail(
        'dotnet',
        ['build', targetProj, '--no-restore', '-nologo', '-v:minimal'],
        projDir,
        30_000
      );
      append(parseDotnetBuildOutput(output, projDir));
      toolsRun.push(tool);
      continue;
    }

    if (tool === 'tsc') {
      if (!hasTsFiles || !avail.tsc || !avail._meta.tsconfigDir) {
        toolsSkipped.push(tool);
        continue;
      }
      const tscCwd = avail._meta.tsconfigDir;
      const output = avail._meta.localTsc
        ? runCommandAllowFail(
            process.execPath,
            [avail._meta.localTsc, '--noEmit', '--pretty', 'false'],
            tscCwd,
            20_000
          )
        : runCommandAllowFail('tsc', ['--noEmit', '--pretty', 'false'], tscCwd, 20_000);
      append(parseTscOutput(output, tscCwd));
      toolsRun.push(tool);
      continue;
    }

    if (tool === 'pwsh') {
      if (psFiles.length === 0 || !avail.pwsh) {
        toolsSkipped.push(tool);
        continue;
      }
      if (options.existingPsErrorMap instanceof Map) {
        // Already collected during baseline scan — avoid spawning a duplicate PowerShell process
        toolsRun.push(tool);
        continue;
      }
      const psMap = batchValidatePowerShellFiles(psFiles);
      if (psMap) {
        for (const [normKey, list] of psMap.entries()) {
          append(
            list.map((d) => ({
              fileKey: normKey,
              diagnostic: { ...d, category: 'tool' },
            }))
          );
        }
        toolsRun.push(tool);
      } else {
        toolsSkipped.push(tool);
      }
      continue;
    }

    if (tool === 'pssa') {
      if (psFiles.length === 0 || !avail.pssa || !avail._meta.psShell) {
        toolsSkipped.push(tool);
        continue;
      }
      const output = runCommandAllowFail(
        avail._meta.psShell,
        ['-NoProfile', '-NonInteractive', '-Command', PSSA_SCRIPT],
        targetDir,
        20_000,
        JSON.stringify(psFiles)
      );
      append(parsePsScriptAnalyzerOutput(output));
      toolsRun.push(tool);
      continue;
    }

    if (tool === 'python') {
      if (pyFiles.length === 0 || !avail.python) {
        toolsSkipped.push(tool);
        continue;
      }
      if (options.existingPyErrorMap instanceof Map) {
        toolsRun.push(tool);
        continue;
      }
      const pyMap = batchValidatePythonFiles(pyFiles);
      if (pyMap) {
        for (const [normKey, list] of pyMap.entries()) {
          append(
            list.map((d) => ({
              fileKey: normKey,
              diagnostic: { ...d, category: 'tool' },
            }))
          );
        }
        toolsRun.push(tool);
      } else {
        toolsSkipped.push(tool);
      }
      continue;
    }

    if (tool === 'ruff') {
      if (pyFiles.length === 0 || !avail.ruff) {
        toolsSkipped.push(tool);
        continue;
      }
      const output = runCommandAllowFail(
        'ruff',
        ['check', '--output-format', 'json', '--no-fix', targetDir],
        targetDir,
        20_000
      );
      append(parseRuffOutput(output, targetDir));
      toolsRun.push(tool);
    }
  }

  return {
    diagnosticsByNorm,
    summary: {
      enabled: true,
      toolsRun,
      toolsSkipped,
      totalAdded,
    },
  };
}
