# Start ConceptCast Studio server for desktop and mobile phone review
param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$lanIp = "127.0.0.1"
try {
    $route = Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1
    if ($route) {
        $ipObj = Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike "169.254.*" } | Select-Object -First 1
        if ($ipObj) { $lanIp = $ipObj.IPAddress }
    }
} catch {}

Write-Host ""
Write-Host "ConceptCast Studio" -ForegroundColor Cyan
Write-Host "  Desktop URL : http://localhost:$Port"
Write-Host "  Phone URL   : http://${lanIp}:$Port  (connect phone to the same Wi-Fi)"
Write-Host "  Press Ctrl+C to stop."
Write-Host ""

python -m uvicorn backend.main:app --host 0.0.0.0 --port $Port
