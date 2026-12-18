# CLI Contract

## Command

```text
python -m claims.validate_cli [folder]
```

| Argument | Required | Description |
|----------|----------|-------------|
| folder | no | Folder of `.md` claim files, absolute or relative. Default: `input-folder` in `.env` (or `CLAIMS_INPUT_FOLDER`), else `documents/claims_intake` (same rule as feature 001) |

## Settings (`.env`, git-ignored)

| Key | Required | Meaning |
|-----|----------|---------|
| `model` | yes | Groq model name |
| `groq-api-key` | yes | Groq API key (never printed) |
| `input-folder` | no | Default claims folder |
| `reference-db` | no | Reference database file. Default `data/reference.db` in the project |
| `reports-folder` | no | Where report files are saved. Default `reports` in the project |

## Console output

```text
Total claims: 3
Valid claims: 1
Invalid claims: 2
Fields: 88 valid, 4 invalid
Groq API used: yes (1 of 3 files)
Invalid claim details:
  claim_004.md: patient (patient not found)
  claim_005.md: patient.date_of_birth (does not match reference), provider.specialty (does not match reference)
Report saved: C:\...\reports\validation-report-20261214-101500.json
```

- First lines (spec FR-018, revision 2026-12-17): `Total claims: {n}`, `Valid claims: {valid}`, `Invalid claims: {invalid}`, `Fields: {valid_fields} valid, {invalid_fields} invalid`, then `Groq API used: no` or `Groq API used: yes ({groq_calls} of {n} files)`. The list of invalid claims that follows has the header `Invalid claim details:`. (Replaces the earlier single line `Validated {n} claims: ...`.)
- The `Invalid claim details:` block is omitted when every claim is valid. Each line is `<source_file>: <field> (<reason>), ...`.
- The last line is the saved report path. For an empty folder the counts are all 0, the Groq line reads `Groq API used: no`, and a report with no claims is still saved.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Run completed and the report was saved (some claims may be invalid) |
| 1 | Claims folder not found or not a folder: `Error: folder not found: <path>` on stderr |
| 2 | No longer used (spec 001 FR-013, 2026-12-17). A missing `model` or `groq-api-key` prints `Note: missing '<key>' in .env; only JSON claim files can be read.` on stderr and the run continues; non-JSON claim files are marked invalid |
| 3 | Reference database problem on stderr: `Error: reference database not found: <path>` or `Error: reference database is missing table or column: <name>`; no report is written |

## Report file

- Path: `<reports-folder>/validation-report-YYYYMMDD-HHMMSS.json`; a clash adds `-1`, `-2`, never overwrites.
- Content: the `ValidationReport` JSON in data-model.md, UTF-8, indented 2 spaces.
- The file holds claim and reference values (synthetic in this repository); it is git-ignored.

## Seed command (demo database)

```text
python -m claims.seed_reference [path] [--force]
```

Creates the three tables and synthetic demo rows in `path` (default: the configured `reference-db`). Exit 1 if the file exists and `--force` is not given.
