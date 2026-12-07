# Requirements evaluation corpus

Add one UTF-8 `.txt` file per posting here and add its labels to `labels.json`.
Each label contains a short source snippet and one expected type:
`responsibility`, `required`, `preferred`, or `company`.

The initial entries point at the two existing synthetic/read-only exports so the
harness is runnable now. They are development entries. Mark four or five future
entries with `holdout: true`; holdout files are never used for rule or prompt
changes and are reported separately.
Field-evaluation corpus files must contain public job-posting text only. Do not add personal data, CV text, contact details, notes, credentials or private job records.
