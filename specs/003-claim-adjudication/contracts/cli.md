# CLI Contract: `python -m claims.adjudicate_cli`

## Commands

| Command | Does |
|---------|------|
| `adjudicate_cli [run] [folder]` | Read and validate the folder (features 001 and 002), then adjudicate every valid claim. `run` is the default |
| `adjudicate_cli pending` | List claims waiting for review |
| `adjudicate_cli resume <claim_id> --decision pay\|reject [--note TEXT] [--reviewer NAME] [--payee provider\|member]` | Resume a pended claim. `--payee` is required with `pay` when the claim was pended for `SETTLEMENT_MODE` (feature 004) |

Folder choice is the same as feature 002: argument, else `input-folder` in `.env`, else `documents/claims_intake`.

## Settings (`.env`, all optional)

| Key | Default | Environment variable |
|-----|---------|----------------------|
| `reference-db` | `data/reference.db` | `CLAIMS_REFERENCE_DB` |
| `claims-db` | `data/claims.db` | `CLAIMS_CLAIMS_DB` |
| `checkpoint-db` | `data/checkpoints.db` | `CLAIMS_CHECKPOINT_DB` |
| `reports-folder` | `reports` | `CLAIMS_REPORTS_FOLDER` |
| `remittances-folder` | `remittances` | `CLAIMS_REMITTANCES_FOLDER` (feature 004) |
| `model`, `groq-api-key` | none | `CLAIMS_MODEL`, `GROQ_API_KEY` |

Without a model, borderline medical reviews pend instead of calling Groq.

## `run` console output

The feature 002 validation summary first, then:

```text
Adjudication:
Total claims: 3
Pay: 1
Pend: 1
Reject: 0
Skipped: 1
Plan paid: INR 495.00
Groq API used: no
Payments: 1 instructed, 0 no payment due
Pended claims:
  CLM-2026-00003: PRIOR_AUTH line 1 (prior authorization required)
Skipped claims:
  claim2.md: failed validation
Remittances: C:\...\remittances
Adjudication report saved: C:\...\reports\adjudication-report-20261217-101500.json
```

- `Plan paid:` lists each currency as `<CUR> <amount>` separated by `, `, or `none` when nothing was paid.
- `Groq API used: yes (<n> of <total> claims)` when the medical reviewer was called.
- The `Pended claims:` and `Skipped claims:` blocks are omitted when empty.
- `Payments:` (feature 004) is shown when at least one payment record was written; `Remittances:` when at least one claim reached pay or reject.

## `pending` output

```text
Pending claims: 1
  CLM-2026-00003: proposed plan paid INR 495.00; PRIOR_AUTH line 1 (prior authorization required)
```

`Pending claims: 0` when none.

## `resume` output

```text
CLM-2026-00003: pay (decided by reviewer)
Plan paid: INR 495.00
Payment: PAY-CLM-2026-00003 to member PAT-10492 (instructed)
Remittance: C:\...\remittances\remittance-CLM-2026-00003.json
```

The `Payment:` line is omitted for a reject. `--reviewer` defaults to `reviewer`.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Claims folder not found |
| 3 | Reference database problem (missing file, table or column); message suggests `python -m claims.seed_reference --force` when adjudication tables are missing |
| 4 | Resume refused: claim not pending, or `--payee` missing when required |

Errors go to stderr as `Error: <message>`. The API key and claim contents are never printed beyond IDs, amounts and rule reasons.
