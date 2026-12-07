# Running AI Job Assistant

## Start and stop

From any PowerShell folder:

```powershell
& "C:\path\to\AI Job Assistant v2\scripts\start_app.ps1" -Open
& "C:\path\to\AI Job Assistant v2\scripts\stop_app.ps1"
Invoke-RestMethod http://127.0.0.1:8765/api/health
```

The production-style local server uses `127.0.0.1:8765` and serves `frontend/dist`. Build it first with `Set-Location frontend; npm run build`. Logs are in `%LOCALAPPDATA%\AI Job Assistant v2\logs\app.log` (and the stderr companion if present).

The database is `AIJA_V2_DB_PATH` when set; otherwise `%LOCALAPPDATA%\AI Job Assistant v2\development.db`. Backups are beside it in `backups\`. The scripts never choose another database.

On each start, a matching `development_YYYYMMDD_HHMM.db` backup is created unless the newest matching backup is less than 12 hours old. Only that exact database filename pattern inside the adjacent `backups` folder is eligible for keep-10 rotation; unrelated files are left alone. A manual file using that exact pattern is treated as an app backup and may be removed when it falls outside the newest ten.

## Auto start

Dry-run first:

```powershell
& "C:\path\to\AI Job Assistant v2\scripts\install_autostart.ps1" -WhatIf
& "C:\path\to\AI Job Assistant v2\scripts\install_autostart.ps1"
& "C:\path\to\AI Job Assistant v2\scripts\uninstall_autostart.ps1" -WhatIf
& "C:\path\to\AI Job Assistant v2\scripts\uninstall_autostart.ps1"
```

The task runs for the current user at logon, after a short delay, without administrator rights.

## Updating after code changes

```powershell
& "C:\path\to\AI Job Assistant v2\scripts\stop_app.ps1"
Set-Location "C:\path\to\AI Job Assistant v2"
git pull
Set-Location frontend
npm run build
Set-Location ..
& .\scripts\start_app.ps1
```

## Separate release folder

Keep the running copy outside OneDrive and develop elsewhere:

```powershell
Set-Location C:\Users\dilsh\Projects
git -C "C:\Users\dilsh\OneDrive\Documents\Personal docs\Projects\AI Job Assistant v2" worktree add "C:\Users\dilsh\Projects\ai-job-assistant-release" main
Set-Location "C:\Users\dilsh\Projects\ai-job-assistant-release"
git switch --detach main
```

Run the release copy from its own folder and keep development on `stage2-ui` in the original worktree. Never put the database inside OneDrive or another synced folder; set `AIJA_V2_DB_PATH` to a local path instead.
