# Register Cutaway Lab Shorts Studio to start silently at Windows login (always-on host server)
$ErrorActionPreference = "Stop"
$projectDir = Split-Path -Parent $PSScriptRoot
$scriptPath = Join-Path $projectDir "scripts\start_studio.ps1"
$taskName = "CutawayLabStudio"

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -RestartCount 5 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Description "Runs Cutaway Lab Shorts Studio server and YouTube uploader automatically in the background" -Force

Write-Host "Registered scheduled task '$taskName'. It will launch automatically when you sign in to Windows." -ForegroundColor Green
Write-Host "To start it right now: Start-ScheduledTask -TaskName $taskName"
Write-Host "To remove it later   : Unregister-ScheduledTask -TaskName $taskName -Confirm:`$false"
