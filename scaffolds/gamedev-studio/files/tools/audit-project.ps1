param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
)

$ErrorActionPreference = 'Stop'
$failures = New-Object System.Collections.Generic.List[string]
$warnings = New-Object System.Collections.Generic.List[string]

Write-Host "=== Game Studio Audit ($RepoRoot) ==="

# 1. Core Studio Files & Day-0 Skills Check
$requiredFiles = @(
    'AGENTS.md',
    'README.md',
    '.gitignore',
    'docs/studio/VISION.md',
    'docs/studio/METRICS.md',
    'docs/studio/ROADMAP.md',
    'docs/studio/SYSTEMS.md',
    'docs/studio/ASSETS.md',
    'docs/studio/STATE.md',
    'docs/slices/_TEMPLATE-slice-spec.md',
    'docs/board/templates/playtest-card.md',
    '.agents/rules/unreal-game-architecture.md',
    '.agents/rules/blender-to-unreal-pipeline.md',
    '.agents/skills/creative-director-intake/SKILL.md',
    '.agents/skills/game-producer/SKILL.md',
    '.agents/skills/gameplay-3cs-and-feel/SKILL.md',
    '.agents/skills/art-direction-lookdev/SKILL.md',
    '.agents/skills/unreal-mcp-core/SKILL.md',
    '.agents/skills/blender-asset-pipeline/SKILL.md',
    '.agents/skills/capability-scout/SKILL.md',
    '.agents/skills/skill-refiner/SKILL.md',
    'tools/unreal/mcp_client.py',
    'tools/unreal/unreal-mcp.ps1',
    'tools/unreal/capture-viewport.ps1',
    'tools/blender/render_contact_sheet.py'
)
foreach ($rel in $requiredFiles) {
    $full = Join-Path $RepoRoot $rel
    if (-not (Test-Path $full)) {
        $failures.Add("Missing required studio file: $rel")
    }
}

# 2. AGENTS.md Line Budget Check (<= 120 lines)
$agentsFile = Join-Path $RepoRoot 'AGENTS.md'
if (Test-Path $agentsFile) {
    $agentsLines = (Get-Content $agentsFile).Count
    if ($agentsLines -gt 120) {
        $failures.Add("AGENTS.md exceeds 120-line budget ($agentsLines lines). Condense or move details to .agents/skills/.")
    } else {
        Write-Host "[PASS] AGENTS.md line budget: $agentsLines / 120 lines"
    }
}

# 3. Skills Frontmatter & Line Budget Check (<= 200 lines)
$skillFiles = Get-ChildItem -Path (Join-Path $RepoRoot '.agents/skills') -Filter 'SKILL.md' -Recurse -ErrorAction SilentlyContinue
if (-not $skillFiles -or $skillFiles.Count -eq 0) {
    $failures.Add("No skills found under .agents/skills/*/SKILL.md")
} else {
    foreach ($sf in $skillFiles) {
        $lines = Get-Content $sf.FullName
        $raw = Get-Content $sf.FullName -Raw
        $skillDir = $sf.Directory.Name
        if ($lines.Count -gt 200) {
            $failures.Add("Skill '$skillDir' exceeds 200-line cap ($($lines.Count) lines). Run skill-refiner condensation.")
        }
        $hasValidFrontmatter = $false
        if ($raw -match '(?s)\A---\r?\n(?<fm>.*?)\r?\n---(?:\r?\n|\z)') {
            $fm = $Matches['fm']
            $hasName = $fm -match '(?m)^name:\s*(?![>|][+-]?\s*$)\S+'
            $hasDesc = $fm -match '(?m)^description:\s*(?:(?![>|][+-]?\s*$)\S+|[>|][+-]?\s*\r?\n[ \t]+\S+)'
            $hasValidFrontmatter = $hasName -and $hasDesc
        }
        if (-not $hasValidFrontmatter) {
            $failures.Add("Skill '$skillDir' is missing required YAML frontmatter (name + description).")
        } else {
            Write-Host "[PASS] Skill '$skillDir': $($lines.Count) / 200 lines"
        }
    }
}

# 4. Toolchain & MCP Endpoint Status (Non-Blocking Warnings when Editor/Blender closed)
$ueRegDir = (Get-ItemProperty 'HKLM:\SOFTWARE\EpicGames\Unreal Engine\5.8' -ErrorAction SilentlyContinue).InstalledDirectory
$ueCandidates = @($env:UE_EDITOR_EXE) + @(
    if ($ueRegDir) { Join-Path $ueRegDir 'Engine\Binaries\Win64\UnrealEditor.exe' }
) + @(
    'C', 'D', 'E' | ForEach-Object { "${_}:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe" }
)
$ueExe = $ueCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

$blenderCandidates = @($env:BLENDER_EXE) + @(
    'C', 'D', 'E' | ForEach-Object { "${_}:\Program Files\Blender Foundation\Blender 5.2\blender.exe" }
)
$blenderExe = $blenderCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if ($ueExe) { Write-Host "[PASS] UE 5.8 binary verified: $ueExe" } else { $warnings.Add("UE 5.8 binary not found (set UE_EDITOR_EXE if installed in a custom path)") }
if ($blenderExe) { Write-Host "[PASS] Blender 5.2 binary verified: $blenderExe" } else { $warnings.Add("Blender 5.2 binary not found (set BLENDER_EXE if installed in a custom path)") }

foreach ($probe in @(
    @{ Name = 'UE 5.8 MCP (:8000)'; Port = 8000 },
    @{ Name = 'Blender 5.2 Interactive MCP (:9876)'; Port = 9876 }
)) {
    $sock = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $sock.BeginConnect('127.0.0.1', $probe.Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(250) -and $sock.Connected) {
            Write-Host "[LIVE] $($probe.Name) is listening."
        } else {
            Write-Host "[IDLE] $($probe.Name) not currently listening (expected when project/GUI is closed)."
        }
    } catch {
        Write-Host "[IDLE] $($probe.Name) not currently listening."
    } finally {
        $sock.Close()
    }
}

if ($warnings.Count -gt 0) {
    foreach ($w in $warnings) { Write-Host "[WARN] $w" }
}
if ($failures.Count -gt 0) {
    foreach ($f in $failures) { Write-Host "[FAIL] $f" }
    exit 1
}
Write-Host "=== STUDIO AUDIT PASSED ==="
exit 0
