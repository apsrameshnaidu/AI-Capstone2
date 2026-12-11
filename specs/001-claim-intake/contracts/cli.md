# CLI Contract: Claim Intake

## Command

```text
python -m claims.cli [folder]
```

| Argument | Required | Description |
|----------|----------|-------------|
| folder | no | Path to a folder containing `.md` claim files. Default: `documents/claims_intake` |

## Output (stdout)

For each claim, in file-name order:

```text
=== claim_001.md (valid) ===
{
  "source_file": "claim_001.md",
  "claim_id": "CLM-1001",
  ...
  "status": "valid",
  "problems": []
}
```

Then a summary line:

```text
Summary: 3 files, 2 valid, 1 invalid
```

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Run completed (even if some claims are invalid or the folder has no `.md` files) |
| 1 | Folder missing or unreadable |
| 2 | Configuration error (`model` or `groq-api-key` missing from `.env`) |

## Errors (stderr)

- `Error: folder not found: <path>`
- `Error: missing '<key>' in .env` (the key name only, never a value)
