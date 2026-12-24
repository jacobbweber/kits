param(
  [string]$InstallDir = (Join-Path $HOME 'workshop\services\prod\codespace'),
  [switch]$SkipDeploy,
  [switch]$SkipProfile,
  [switch]$UninstallProfile,
  [switch]$Yes
)

$ErrorActionPreference = "Stop"
$MarkerStart = "# >>> CodeSpace 2050 >>>"
$MarkerEnd   = "# <<< CodeSpace 2050 <<<"
$Utf8NoBom   = New-Object System.Text.UTF8Encoding($false)
$SourceDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$RuntimeDir  = $SourceDir

function Build-ProfileBlock([string]$LauncherPath) {
  $escaped = $LauncherPath -replace "'", "''"
  $tpl = @'
# >>> CodeSpace 2050 >>>
function Start-CodeSpace {
  param(
    [Alias('RepoPath')]
    [Parameter(Position = 0)]
    [string]$Path = (Get-Location).Path,
    [int]$Port = 5179,
    [switch]$NoTests,
    [switch]$HostTools,
    [switch]$Open
  )
  $launcher = '__CODESPACE_LAUNCHER__'
  if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    Write-Host "[CodeSpace] Launcher not found at: $launcher" -ForegroundColor Red
    return
  }
  & $launcher -Path $Path -Port $Port -NoTests:$NoTests -HostTools:$HostTools -Open:$Open
}
# <<< CodeSpace 2050 <<<
'@
  return $tpl.Replace('__CODESPACE_LAUNCHER__', $escaped)
}

function Update-ProfileFile([string]$ProfilePath, [string]$Block, [switch]$Remove) {
  $existing = ""
  $exists = Test-Path -LiteralPath $ProfilePath -PathType Leaf
  if ($exists) {
    $existing = [System.IO.File]::ReadAllText($ProfilePath)
  }

  $pattern = '(?s)\r?\n?' + [regex]::Escape($MarkerStart) + '.*?' + [regex]::Escape($MarkerEnd) + '\r?\n?'
  $hasBlock = $existing -match $pattern

  if ($Remove) {
    if (-not $exists -or -not $hasBlock) {
      Write-Host "  [Skip] No CodeSpace block found in: $ProfilePath" -ForegroundColor DarkGray
      return
    }
    $updated = [regex]::Replace($existing, $pattern, [Environment]::NewLine).TrimEnd()
    if ($updated.Length -gt 0) { $updated = $updated + [Environment]::NewLine }
    [System.IO.File]::WriteAllText($ProfilePath, $updated, $Utf8NoBom)
    Write-Host "  [Removed] CodeSpace block from: $ProfilePath" -ForegroundColor Yellow
    return
  }

  $parent = Split-Path -Parent $ProfilePath
  if (-not (Test-Path -LiteralPath $parent)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
  }

  if ($hasBlock) {
    $safeRepl = ([Environment]::NewLine + $Block + [Environment]::NewLine).Replace('$', '$$')
    $updated = [regex]::Replace($existing, $pattern, $safeRepl)
    $updated = $updated.TrimStart("`r", "`n")
    [System.IO.File]::WriteAllText($ProfilePath, $updated, $Utf8NoBom)
    Write-Host "  [Updated] Existing CodeSpace block in: $ProfilePath" -ForegroundColor Green
  } else {
    if ($existing.Length -gt 0) {
      $sep = if ($existing.EndsWith("`n")) { [Environment]::NewLine } else { [Environment]::NewLine + [Environment]::NewLine }
      $updated = $existing + $sep + $Block + [Environment]::NewLine
    } else {
      $updated = $Block + [Environment]::NewLine
    }
    [System.IO.File]::WriteAllText($ProfilePath, $updated, $Utf8NoBom)
    Write-Host "  [Added] CodeSpace block to: $ProfilePath" -ForegroundColor Green
  }
}

# Step A: Optional portable runtime deploy
if (-not $SkipDeploy -and -not $UninstallProfile) {
  $doDeploy = $true
  if (-not $Yes) {
    $ans = Read-Host "Deploy portable CodeSpace to '$InstallDir'? [Y/n] (or enter a custom path)"
    if ($ans -match '^(n|no)$') {
      $doDeploy = $false
      Write-Host "[CodeSpace] Skipping copy; profiles will point to current folder: $SourceDir" -ForegroundColor Cyan
    } elseif (-not [string]::IsNullOrWhiteSpace($ans) -and -not ($ans -match '^(y|yes)$')) {
      $InstallDir = $ans.Trim().Trim('"')
    }
  }

  if ($doDeploy) {
    $srcFull = [System.IO.Path]::GetFullPath($SourceDir).TrimEnd('\', '/')
    $dstFull = [System.IO.Path]::GetFullPath($InstallDir).TrimEnd('\', '/')
    if ($srcFull.Equals($dstFull, [System.StringComparison]::OrdinalIgnoreCase)) {
      Write-Host "[CodeSpace] Already located at target directory: $dstFull" -ForegroundColor Cyan
      $RuntimeDir = $dstFull
    } else {
      if (-not (Test-Path -LiteralPath $dstFull)) {
        New-Item -ItemType Directory -Path $dstFull -Force | Out-Null
      }
      $items = @('dist', 'scripts', 'src', 'vendor', 'package.json', 'start-codespace.ps1', 'start-codespace.cmd', 'setup-codespace.ps1', 'PORTABLE_README.txt')
      foreach ($item in $items) {
        $itemSrc = Join-Path $srcFull $item
        if (Test-Path -LiteralPath $itemSrc) {
          $itemDst = Join-Path $dstFull $item
          Copy-Item -LiteralPath $itemSrc -Destination $itemDst -Recurse -Force
        }
      }
      Write-Host "[CodeSpace] Deployed portable runtime to: $dstFull" -ForegroundColor Green
      $RuntimeDir = $dstFull
    }
  }
}

# Step B: Safe, idempotent PowerShell profile setup (only for shells actually installed)
if (-not $SkipProfile) {
  $docsDir = [Environment]::GetFolderPath('MyDocuments')
  $targets = @()

  $ps51 = Get-Command powershell.exe -ErrorAction SilentlyContinue
  if ($ps51) {
    $targets += @{
      Name = 'Windows PowerShell 5.1'
      Path = Join-Path $docsDir 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1'
    }
  } else {
    Write-Host "[CodeSpace] Windows PowerShell 5.1 (powershell.exe) not detected - skipping." -ForegroundColor DarkGray
  }

  $ps7 = Get-Command pwsh.exe -ErrorAction SilentlyContinue
  if (-not $ps7) { $ps7 = Get-Command pwsh -ErrorAction SilentlyContinue }
  if ($ps7) {
    $targets += @{
      Name = 'PowerShell 7+'
      Path = Join-Path $docsDir 'PowerShell\Microsoft.PowerShell_profile.ps1'
    }
  } else {
    Write-Host "[CodeSpace] PowerShell 7 (pwsh) not detected - skipping." -ForegroundColor DarkGray
  }

  $launcherPath = Join-Path $RuntimeDir 'start-codespace.ps1'
  $block = Build-ProfileBlock $launcherPath

  foreach ($t in $targets) {
    $pPath = $t.Path
    $hasExisting = $false
    if (Test-Path -LiteralPath $pPath -PathType Leaf) {
      $raw = [System.IO.File]::ReadAllText($pPath)
      $hasExisting = $raw.Contains($MarkerStart) -and $raw.Contains($MarkerEnd)
    }
    if ($UninstallProfile) {
      $actionLabel = "Remove Start-CodeSpace block from"
    } elseif ($hasExisting) {
      $actionLabel = "Update existing Start-CodeSpace block in"
    } else {
      $actionLabel = "Add Start-CodeSpace function to"
    }

    $proceed = $true
    if (-not $Yes) {
      $ans = Read-Host "$actionLabel $($t.Name) profile ($pPath)? [Y/n]"
      if ($ans -match '^(n|no)$') { $proceed = $false }
    }
    if ($proceed) {
      Update-ProfileFile -ProfilePath $pPath -Block $block -Remove:$UninstallProfile
    } else {
      Write-Host "  [Skip] Left $($t.Name) profile untouched." -ForegroundColor DarkGray
    }
  }
}

# Step C: Concise summary
if (-not $UninstallProfile) {
  $mcpPath = (Join-Path $RuntimeDir 'scripts\mcp-server.mjs') -replace '\\', '/'
  Write-Host ""
  Write-Host "[CodeSpace] Setup complete." -ForegroundColor Green
  Write-Host "  Runtime directory : $RuntimeDir"
  Write-Host "  Usage (new shell) : Start-CodeSpace -Path . -Open"
  Write-Host "  MCP server path   : $mcpPath"
  Write-Host ""
  Write-Host "  VS Code MCP snippet:" -ForegroundColor Cyan
  Write-Host ('  { "servers": { "codespace": { "command": "node", "args": ["' + $mcpPath + '", "--dir", "${workspaceFolder}"] } } }')
}
