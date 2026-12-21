# Implementation Plan: Claim Payment (Settlement and Remittance)

**Branch**: `004-claim-payment` | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-claim-payment/spec.md`

## Summary

Add the **Payment Agent** (`src/claims/agents/payment_agent.py`) as plain functions: `settle()` decides the payee from the settlement mode and builds a `PaymentRecord`; `build_remittance()` builds the remittance advice dict with reason code descriptions; `save_remittance()` writes it to a new file. The feature 003 adjudication graph gets two real nodes in place of its pass-throughs: `settle` (pay only) and `remit` (pay and reject), both before `record`. `record` also stores the payment and remittance path in `claims.db` (`payments`, `remittances` tables). The `SETTLEMENT_MODE` rule (feature 003) pends claims with no recognized mode; `resume ... --payee` supplies the payee.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: none new (uses the feature 003 graph, models and databases).

**Storage**: `claims.db` gains `payments` and `remittances` tables. Remittance files go to a remittances folder (default `remittances`, `.env` key `remittances-folder`, environment variable `CLAIMS_REMITTANCES_FOLDER`), one file per claim, never overwritten.

**Testing**: `pytest`, offline; remittance files in `tmp_path`; in-memory databases.

**Constraints**: payment records are instructions only; no network calls. Remittance is a simplified JSON format and must not be labelled X12 835. The remittance file holds claim amounts and IDs; it is git-ignored.

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Simplicity First | PASS | Two plain functions plus a file writer; no new dependency. |
| II. Three-Stage Claim Pipeline | PASS | Payment is its own agent with structured input (`AdjudicatedClaim`) and output (`PaymentRecord`, remittance). |
| III. Minimal Frameworks, No Web App | PASS | No new framework; graph wiring only. |
| IV. Basic Tests | PASS | Payee decision, payment record, remittance and resume path, success and failure. |
| V. Code Quality | PASS | Ruff, type hints, docstrings. |
| VI. Safe Handling of Data | PASS | No real payment systems; remittances explain every amount with reason codes; folder git-ignored. |

## Project Structure

```text
specs/004-claim-payment/
├── spec.md
├── plan.md
├── data-model.md
├── quickstart.md
├── checklists/requirements.md
└── tasks.md

src/claims/
├── agents/payment_agent.py   # settle(), build_remittance(), save_remittance()
├── adjudication_models.py    # + PaymentRecord
├── adjudication_db.py        # + payments, remittances tables and writers
├── adjudication_graph.py     # settle and remit nodes
├── adjudication_report.py    # + Payments line and remittances folder
├── adjudicate_cli.py         # + --payee on resume
└── config.py                 # + load_remittances_folder()

tests/
├── test_payment_agent.py
└── (additions to) test_adjudication_graph.py, test_adjudicate_cli.py
```

## Complexity Tracking

No violations.

## Revision 2026-12-18 (feature 005)

The CLI no longer moves results between graphs. `adjudicate_cli` now runs the one agent pipeline in `src/claims/pipeline_graph.py` (`specs/005-agent-orchestration`), whose `adjudicate_claims` step runs the per-claim graph, including the `settle` and `remit` steps of this feature, unchanged.
