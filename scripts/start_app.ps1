param([switch]$Open)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Port = 8765
$LocalData = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA "AI Job Assistant v2" } else { Join-Path $env:USERPROFILE "AppData\Local\AI Job Assistant v2" }
$Db = if ($env:AIJA_V2_DB_PATH) { [IO.Path]::GetFullPath($env:AIJA_V2_DB_PATH) } else { Join-Path $LocalData "development.db" }
$LogDir = Join-Path $LocalData "logs"
$PidFile = Join-Path $LocalData "app.pid"
if (-not (Test-Path $Python)) { throw "Python virtual environment missing: $Python" }
if (-not (Test-Path $Db)) { throw "Configured V2 database does not exist: $Db" }
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$health = $null
try { $health = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2 } catch {}
if ($health.status -eq "ok") { if ($Open) { Start-Process "http://127.0.0.1:$Port/" }; exit 0 }
$listener = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object { $_.Port -eq $Port -and $_.Address.ToString() -eq "127.0.0.1" }
if ($listener) { throw "Port $Port is in use but the app health route did not answer." }
$backupDir = Join-Path (Split-Path $Db -Parent) "backups"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$latest = Get-ChildItem $backupDir -Filter "development_*.db" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $latest -or ((Get-Date) - $latest.LastWriteTime).TotalHours -ge 12) {
  $stamp = Get-Date -Format "yyyyMMdd_HHmm"
  try { Copy-Item $Db (Join-Path $backupDir "development_$stamp.db") -Force; foreach ($suffix in @("-wal", "-shm")) { if (Test-Path "$Db$suffix") { Copy-Item "$Db$suffix" (Join-Path $backupDir "development_$stamp.db$suffix") -Force } }; Get-ChildItem $backupDir -Filter "development_*.db" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 10 | Remove-Item -Force } catch { Write-Warning "Database backup failed; starting anyway: $($_.Exception.Message)" }
}
$log = Join-Path $LogDir "app.log"
if (Test-Path $log) { Move-Item $log (Join-Path $LogDir ("app_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmmss"))) -Force }
Get-ChildItem $LogDir -Filter "app*.log" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 5 | Remove-Item -Force
$env:AIJA_V2_DB_PATH = $Db
$errLog = Join-Path $LogDir "app-error.log"
$proc = Start-Process -FilePath $Python -ArgumentList "-m uvicorn app.main:app --app-dir api --host 127.0.0.1 --port $Port" -WorkingDirectory $Root -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError $errLog -PassThru
Set-Content $PidFile $proc.Id
if ($Open) { Start-Process "http://127.0.0.1:$Port/" }
Write-Output "AI Job Assistant started on http://127.0.0.1:$Port (PID $($proc.Id))."
