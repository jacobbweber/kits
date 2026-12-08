param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('status', 'toolsets', 'describe', 'call')]
    [string]$Action,

    [string]$Toolset,
    [string]$Tool,
    [string]$ArgumentsJson = '{}',
    [string]$Url = 'http://127.0.0.1:8000/mcp'
)

$ErrorActionPreference = 'Stop'

function Get-HeaderString($Headers, [string]$Key) {
    foreach ($k in $Headers.Keys) {
        if ($k -ieq $Key) {
            $val = $Headers[$k]
            if ($val -is [System.Array]) { return [string]$val[0] }
            return [string]$val
        }
    }
    return $null
}

function Invoke-UnrealMcpPost([string]$BodyJson, [hashtable]$ExtraHeaders, $WebSession) {
    $headers = @{
        'Content-Type' = 'application/json'
        'Accept'       = 'application/json, text/event-stream'
    }
    if ($ExtraHeaders) {
        foreach ($k in $ExtraHeaders.Keys) { $headers[$k] = $ExtraHeaders[$k] }
    }
    return Invoke-WebRequest -Uri $Url -Method POST -Body $BodyJson -Headers $headers -TimeoutSec 120 -UseBasicParsing -WebSession $WebSession
}

function Expand-SseOrJson([string]$RawContent) {
    if ($RawContent -match 'data:\s*(\{.*\})') { return $Matches[1] }
    return $RawContent
}

if ($Action -eq 'status') {
    $port = ([Uri]$Url).Port
    $sock = New-Object System.Net.Sockets.TcpClient
    $listening = $false
    try {
        $iar = $sock.BeginConnect('127.0.0.1', $port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(300) -and $sock.Connected) { $listening = $true }
    } catch {} finally { $sock.Close() }
    [PSCustomObject]@{
        url       = $Url
        listening = $listening
        hint      = if ($listening) { 'UE 5.8 MCP port is open.' } else { 'Open a .uproject with ModelContextProtocol enabled and bAutoStartServer=True.' }
    } | ConvertTo-Json -Compress
    exit 0
}

if ($ArgumentsJson.StartsWith('@')) {
    $argPath = $ArgumentsJson.Substring(1)
    $ArgumentsJson = Get-Content -LiteralPath $argPath -Raw
}

$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$initPayload = @{
    jsonrpc = '2.0'
    id      = 1
    method  = 'initialize'
    params  = @{
        protocolVersion = '2025-03-26'
        capabilities    = @{}
        clientInfo      = @{ name = 'studio-mcp-cli'; version = '1.0.0' }
    }
} | ConvertTo-Json -Depth 6 -Compress

$initResp = Invoke-UnrealMcpPost -BodyJson $initPayload -ExtraHeaders $null -WebSession $session
$sessionId = Get-HeaderString -Headers $initResp.Headers -Key 'Mcp-Session-Id'
$extra = @{}
if ($sessionId) { $extra['Mcp-Session-Id'] = $sessionId }

try {
    Invoke-UnrealMcpPost -BodyJson '{"jsonrpc":"2.0","method":"notifications/initialized"}' -ExtraHeaders $extra -WebSession $session | Out-Null
} catch {}

switch ($Action) {
    'toolsets' {
        $callArgs = @{ name = 'list_toolsets'; arguments = @{} }
    }
    'describe' {
        if (-not $Toolset) { throw '-Toolset is required when -Action is describe.' }
        $callArgs = @{ name = 'describe_toolset'; arguments = @{ toolset_name = $Toolset } }
    }
    'call' {
        if (-not $Toolset -or -not $Tool) { throw '-Toolset and -Tool are required when -Action is call.' }
        $parsedArgs = $ArgumentsJson | ConvertFrom-Json -AsHashtable
        $callArgs = @{
            name      = 'call_tool'
            arguments = @{
                toolset_name = $Toolset
                tool_name    = $Tool
                arguments    = $parsedArgs
            }
        }
    }
}

$rpcBody = @{
    jsonrpc = '2.0'
    id      = 2
    method  = 'tools/call'
    params  = $callArgs
} | ConvertTo-Json -Depth 20 -Compress

$resp = Invoke-UnrealMcpPost -BodyJson $rpcBody -ExtraHeaders $extra -WebSession $session
$jsonText = Expand-SseOrJson -RawContent $resp.Content
$parsed = $jsonText | ConvertFrom-Json

if ($parsed.error) {
    $parsed.error | ConvertTo-Json -Depth 10
    exit 1
}
foreach ($item in $parsed.result.content) {
    if ($item.text) { Write-Output $item.text }
}
