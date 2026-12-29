# Start an optional free HTTPS tunnel so the Cutaway Lab mobile app can reach your PC over 4G/5G from anywhere
param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$cloudflared = Get-Command cloudflared -ErrorAction SilentlyContinue

if (-not $cloudflared) {
    Write-Host ""
    Write-Host "cloudflared is not installed yet." -ForegroundColor Yellow
    Write-Host "Install it once with winget (free, no account required for Quick Tunnel):"
    Write-Host "  winget install Cloudflare.cloudflared" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Then re-run this script:"
    Write-Host "  powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`"" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Copy the generated https://*.trycloudflare.com URL into your Android app:"
    Write-Host "  Tap 'Server' in the top bar (or Settings -> Studio Server URL)."
    exit 1
}

Write-Host "Starting Cloudflare Quick Tunnel to http://localhost:$Port ..." -ForegroundColor Cyan
Write-Host "Copy the https://*.trycloudflare.com URL shown below into your Cutaway Lab Android app -> Server." -ForegroundColor Green
Write-Host "Press Ctrl+C to stop."
Write-Host ""

& $cloudflared.Source tunnel --url "http://localhost:$Port"
