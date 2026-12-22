param(
  [Parameter(Position = 0)][string]$RepoPath = (Get-Location).Path,
  [int]$Port = 5179,
  [switch]$NoTests,
  [switch]$Open
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ArgsList = @((Join-Path $ScriptDir 'scripts\companion-server.mjs'), '--dir', $RepoPath, '--port', "$Port")
if ($NoTests) { $ArgsList += '--no-tests' }

if ($Open) {
  Start-Job -ScriptBlock { param($p) Start-Sleep -Seconds 1; Start-Process "http://127.0.0.1:$p/" } -ArgumentList $Port | Out-Null
}

& node @ArgsList
