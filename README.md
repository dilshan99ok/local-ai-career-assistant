# AI Job Assistant v2

An isolated React + TypeScript and Python API for a focused, job-specific CV tailoring studio. It displays a saved job and its explicit CV recommendation, keeps evidence and term coverage separate, and stores proposal decisions only in v2-owned draft tables.

V1 remains in the sibling `Local AI assistant` repository and is not modified or imported at runtime.

## Prerequisites

- Python 3.10+
- Node.js 20+
- A verified v1 SQLite backup

## Create the isolated development database

```powershell
python scripts/create_dev_database.py `
  --source-backup "C:\path\to\verified-backup\career_intelligence.db" `
  --target "$env:LOCALAPPDATA\AI Job Assistant v2\development.db" `
  --live-v1 "$env:LOCALAPPDATA\AI Career Assistant\career_intelligence.db"
```

The copy uses SQLite's backup API and writes a local manifest beside the target. Both files remain outside Git. The script refuses to use the live v1 database as its source or target.

## Run the API

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r api\requirements.txt
$env:AIJA_V2_DB_PATH = "$env:LOCALAPPDATA\AI Job Assistant v2\development.db"
$env:AIJA_V1_LIVE_DB_PATH = "$env:LOCALAPPDATA\AI Career Assistant\career_intelligence.db"
.\.venv\Scripts\python -m uvicorn app.main:app --app-dir api --reload --port 8765
```

The API refuses to start if the v2 path resolves to the live v1 database. On startup it creates only the `v2_*` draft tables in the isolated development copy; copied v1 source rows remain immutable.

## Run the frontend

In another terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173/?job=1`. The Vite development proxy sends `/api` requests to `http://127.0.0.1:8765`.

If that port is occupied, start the API on another port and set the proxy target explicitly:

```powershell
$env:VITE_API_TARGET = "http://127.0.0.1:8766"
npm run dev -- --port 5174
```

The studio keeps source and working-copy text separate. A tailored DOCX download is enabled only when every accepted edit maps to one unique, safely editable text run in the uploaded source DOCX. Unsupported targets remain visible with a limitation instead of falling back to a regenerated document.

## Tests

```powershell
.\.venv\Scripts\python -m unittest discover -s api\tests -t api -p "test_*.py" -v
Set-Location frontend
npm test
npm run build
```

Tests create disposable databases and do not use v1 data.

See `docs/CURRENT_STATE.md` for verified behaviour and the next task.
