# Connect your YouTube channel to ConceptCast Studio via Google OAuth2
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$secretPath = "data\secrets\client_secret.json"
if (-not (Test-Path $secretPath)) {
    Write-Host ""
    Write-Host "Missing OAuth file: $secretPath" -ForegroundColor Yellow
    Write-Host "1. Open https://console.cloud.google.com/apis/library/youtube.googleapis.com and enable YouTube Data API v3."
    Write-Host "2. Configure OAuth consent screen (External -> Testing -> add your Gmail under Test users)."
    Write-Host "3. Open Credentials -> Create Credentials -> OAuth client ID -> Desktop app."
    Write-Host "4. Download the JSON file and save it as: D:\YT\data\secrets\client_secret.json"
    Write-Host "5. Re-run .\scripts\connect_youtube.ps1"
    Write-Host ""
    exit 1
}

Write-Host "Opening Google sign-in in your browser..." -ForegroundColor Cyan
python -c "import sys; sys.path.insert(0,'.'); from backend.youtube_uploader import run_interactive_oauth; res=run_interactive_oauth(); print('CONNECTED:', res)"
