# Field detection evaluation

The corpus directory accepts one public job-posting text file per posting. Fill `tests/corpus/field_labels.csv` with the filename and one allowed expected field: `IT Support`, `Infrastructure and Systems`, `Networking`, `Cloud`, `Cybersecurity` or `Other`. Rows with an empty expected field are ignored.

Rules-only run:

```powershell
Set-Location "C:\path\to\AI Job Assistant v2"
& .\.venv\Scripts\python.exe scripts\eval_field_detection.py
```

Model-enabled run, only when deliberately requested:

```powershell
$env:AIJA_V2_DETAILS_MODEL = "<configured model name>"
$env:OPENAI_API_KEY = "<configured key>"
& .\.venv\Scripts\python.exe scripts\eval_field_detection.py --use-model
```

The output reports three numbers: `correct` is a detected field equal to the label, `wrong` is a nonblank field different from the label, and `blank` is no detected field. The table shows only filenames, expected fields, detected fields and reasons; it never prints posting text.

The `--use-model` run sends only the job title and the first 2000 characters of each description that rules cannot decide, with email addresses and phone numbers removed, to the OpenAI API. It can make a small charge. The default run removes both model settings for the evaluation process and uses rules only.

Only add public job-posting text to `tests/corpus`. Never add CV text, contact details, notes, credentials, personal data or private saved-job records.
