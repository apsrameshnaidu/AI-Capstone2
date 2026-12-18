# Quickstart: Claim Adjudication

All data here is synthetic.

## 1. Install and seed

```bash
uv sync                                              # installs langgraph-checkpoint-sqlite too
uv run python -m claims.seed_reference --force       # recreate reference.db with the adjudication tables
```

`.env` needs `input-folder` (the claims folder). `model` and `groq-api-key` are optional; without them borderline medical reviews pend instead of calling Groq.

## 2. Run adjudication

```bash
uv run python -m claims.adjudicate_cli
```

Expected: the validation summary, then the adjudication summary (`Total claims`, `Pay`, `Pend`, `Reject`, `Skipped`, `Plan paid`, `Groq API used`) and a saved `reports/adjudication-report-<date>-<time>.json`. For the sample claim `CLM-2026-00001` (policy `POL-IND-000001`, 1,500 deductible remaining, 10% copay): line 1 allowed 1,100.00 all to deductible; line 2 allowed 950.00, deductible 400.00, copay 55.00, plan paid 495.00; outcome pay.

## 3. Review a pended claim

```bash
uv run python -m claims.adjudicate_cli pending
uv run python -m claims.adjudicate_cli resume CLM-2026-00003 --decision pay --note "auth on file" --reviewer demo
```

Expected: the claim leaves the pending list and shows `pay (decided by reviewer)`.

## 4. Checks

- Run the command twice: the second run lists the claims as skipped (`already adjudicated` or `already pending`) and plan paid does not change.
- Missing folder: exit 1. Old `reference.db` without adjudication tables: exit 3 with the seed hint.
- Resume a claim that is not pending: exit 4.

## 5. Tests and lint

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
