# Quickstart: Claim Payment

Synthetic data only. Builds on the feature 003 quickstart.

1. Run `uv run python -m claims.adjudicate_cli`. The summary adds `Payments: <n> instructed, <m> no payment due` and `Remittances: <folder>`.
2. Open `remittances/remittance-CLM-2026-00001.json`: payee `member` (reimbursement policy), payment `PAY-CLM-2026-00001`, plan paid 495.00 INR, line reason codes with descriptions.
3. Resume a claim pended for `SETTLEMENT_MODE`: `uv run python -m claims.adjudicate_cli resume <claim_id> --decision pay --payee member`. Without `--payee` the command exits 4.
4. Run `uv run pytest`; all tests pass offline.
