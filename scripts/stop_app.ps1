$ErrorActionPreference = "Stop"
$LocalData = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA "AI Job Assistant v2" } else { Join-Path $env:USERPROFILE "AppData\Local\AI Job Assistant v2" }
$PidFile = Join-Path $LocalData "app.pid"
if (-not (Test-Path $PidFile)) { Write-Output "AI Job Assistant is not running (no PID file)."; exit 0 }
$id = [int](Get-Content $PidFile -Raw).Trim()
$proc = Get-Process -Id $id -ErrorAction SilentlyContinue
if ($proc) { Stop-Process -Id $id; Write-Output "Stopped AI Job Assistant PID $id." } else { Write-Output "AI Job Assistant process $id was already stopped." }
Remove-Item $PidFile -Force
