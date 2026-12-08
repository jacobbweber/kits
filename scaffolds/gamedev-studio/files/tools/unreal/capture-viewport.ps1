param(
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [double]$X = -600,
    [double]$Y = -250,
    [double]$Z = 220,
    [double]$Pitch = -12,
    [double]$Yaw = 20,
    [switch]$ShowUI
)

$ErrorActionPreference = 'Stop'

$outDir = Split-Path -Parent $OutputPath
if ($outDir -and -not (Test-Path $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

$argsObj = @{
    captureTransform = @{
        location = @{ x = $X; y = $Y; z = $Z }
        rotation = @{ pitch = $Pitch; yaw = $Yaw; roll = 0.0 }
        scale    = @{ x = 1.0; y = 1.0; z = 1.0 }
    }
    annotations = @{
        gridSpacing      = 0
        gridExtent       = 0
        gridHeight       = 0
        maxLabelDistance = 0
        classFilter      = $null
        maxLabels        = 0
    }
    bShowUI = [bool]$ShowUI
}

$tmpJson = [System.IO.Path]::GetTempFileName()
try {
    $argsObj | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $tmpJson -Encoding utf8
    $scriptPath = Join-Path $PSScriptRoot 'unreal-mcp.ps1'
    $raw = & $scriptPath -Action call -Toolset 'EditorToolset.EditorAppToolset' -Tool 'CaptureViewport' -ArgumentsJson "@$tmpJson" | Out-String
    $payload = $raw | ConvertFrom-Json
    $b64 = $payload.returnValue.image.data
    if (-not $b64) {
        throw "CaptureViewport returned no image data: $raw"
    }
    [System.IO.File]::WriteAllBytes($OutputPath, [System.Convert]::FromBase64String($b64))
    Write-Output "Saved viewport capture ($((Get-Item $OutputPath).Length) bytes): $OutputPath"
} finally {
    Remove-Item -LiteralPath $tmpJson -ErrorAction SilentlyContinue
}
