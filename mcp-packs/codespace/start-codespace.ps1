param(
  [Alias('RepoPath')]
  [Parameter(Position = 0)]
  [string]$Path = (Get-Location).Path,
  [int]$Port = 5179,
  [switch]$NoTests,
  [switch]$HostTools,
  [switch]$Open
)

$ErrorActionPreference = "Stop"

$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
  Write-Host "[CodeSpace] Node.js 18+ was not found on PATH." -ForegroundColor Red
  exit 1
}

if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
  Write-Host "[CodeSpace] Directory not found: $Path" -ForegroundColor Red
  exit 1
}

$ResolvedPath = (Resolve-Path -LiteralPath $Path).Path
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServerScript = Join-Path $ScriptDir 'scripts\companion-server.mjs'
if (-not (Test-Path -LiteralPath $ServerScript -PathType Leaf)) {
  Write-Host "[CodeSpace] companion-server.mjs not found at: $ServerScript" -ForegroundColor Red
  exit 1
}

function ConvertTo-QuotedArg([string]$Value) {
  return '"' + ($Value -replace '"', '\"') + '"'
}

$argParts = @(
  (ConvertTo-QuotedArg $ServerScript),
  '--dir',
  (ConvertTo-QuotedArg $ResolvedPath),
  '--port',
  "$Port"
)
if ($NoTests) { $argParts += '--no-tests' }
if ($HostTools) { $argParts += '--host-tools' }
$argLine = $argParts -join ' '

$stderrFile = [System.IO.Path]::GetTempFileName()
$stdoutFile = [System.IO.Path]::GetTempFileName()
$proc = $null

try {
  Write-Host "[CodeSpace] Scanning $ResolvedPath..." -ForegroundColor Yellow
  $proc = Start-Process -FilePath $nodeCmd.Source -ArgumentList $argLine -PassThru -NoNewWindow -RedirectStandardError $stderrFile -RedirectStandardOutput $stdoutFile

  $healthUrl = "http://127.0.0.1:$Port/health"
  $deadline = (Get-Date).AddSeconds(120)
  $health = $null

  while ((Get-Date) -lt $deadline) {
    if ($proc.HasExited) {
      $errText = ""
      if (Test-Path -LiteralPath $stderrFile) {
        $errText = ([System.IO.File]::ReadAllText($stderrFile)).Trim()
      }
      Write-Host "[CodeSpace] Companion server exited early (code $($proc.ExitCode))." -ForegroundColor Red
      if ($errText) {
        Write-Host $errText -ForegroundColor Red
      }
      exit $proc.ExitCode
    }
    try {
      $resp = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2 -ErrorAction Stop
      if ($resp.ready -eq $true) {
        $health = $resp
        break
      }
      if ($resp.scanError) {
        Write-Host "[CodeSpace] $($resp.scanError)" -ForegroundColor Red
        exit 1
      }
    } catch {
      # Still starting or scanning; keep polling
    }
    Start-Sleep -Milliseconds 250
  }

  if (-not $health) {
    Write-Host "[CodeSpace] Timed out waiting for initial scan on $healthUrl." -ForegroundColor Red
    exit 1
  }

  $appUrl = "http://127.0.0.1:$Port/"
  Write-Host "[CodeSpace] Ready ($($health.clusters) clusters, $($health.modules) modules, $($health.scanMs)ms) -> $appUrl" -ForegroundColor Green
  Write-Host "[CodeSpace] Press Ctrl+C to stop." -ForegroundColor DarkGray

  if ($Open) {
    Start-Process $appUrl
  }

  while (-not $proc.HasExited) {
    Start-Sleep -Milliseconds 250
  }
} finally {
  if ($proc -and -not $proc.HasExited) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
  }
  if ($stderrFile -and (Test-Path -LiteralPath $stderrFile)) {
    Remove-Item -LiteralPath $stderrFile -Force -ErrorAction SilentlyContinue
  }
  if ($stdoutFile -and (Test-Path -LiteralPath $stdoutFile)) {
    Remove-Item -LiteralPath $stdoutFile -Force -ErrorAction SilentlyContinue
  }
}
