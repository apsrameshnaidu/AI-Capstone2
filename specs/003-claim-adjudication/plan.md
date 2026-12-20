# Implementation Plan: Claim Adjudication

**Branch**: `003-claim-adjudication` | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-claim-adjudication/spec.md`

## Summary

Add the **Adjudication Agent** as the second pipeline stage. A new command runs the existing validation graph (features 001 and 002), then adjudicates each valid claim in its own LangGraph run (thread ID = claim ID): an `adjudicate` node (rules, medical review, pricing and decision; one node because the three always run together), then `pay` / `reject` to the finishing nodes, or `pend` to `open_review -> review` where `interrupt()` pauses the claim until a reviewer resumes it. Rules, pricing and the decision are plain Python. The AI model is used only for borderline diagnosis and procedure pairs (medical review) and can only pend a claim. Paused claims survive between runs through `SqliteSaver` (`langgraph-checkpoint-sqlite`). Final results go to a new local `claims.db`; reference data (new adjudication tables added to `reference.db`) stays read-only.

Feature 004 adds `settle` and `remit` nodes to the same graph between `decide` and `record`; this plan leaves those two nodes as pass-throughs until 004 is built.

## Technical Context

**Language/Version**: Python 3.11+

**Primary Dependencies**: `langgraph` (graph, `interrupt`, `Command`), `langgraph-checkpoint-sqlite` (new, `SqliteSaver`), `langchain-groq` (medical review, in `llm.py` only), Pydantic, `python-dotenv`. Standard library `sqlite3`, `decimal`.

**Storage**: SQLite. `reference.db` (read-only) gains eight adjudication tables. New `claims.db` (read-write, default `data/claims.db`, `.env` key `claims-db`) for adjudications, lines, review tasks, accumulators and the audit log. New `checkpoints.db` (default `data/checkpoints.db`, `.env` key `checkpoint-db`) owned by `SqliteSaver`. Adjudication reports go to the existing reports folder. Tests use `:memory:` databases and `MemorySaver`.

**Testing**: `pytest`, offline. Fake medical reviewer; in-memory reference and claims databases; `MemorySaver` for interrupt and resume.

**Target Platform**: local command line on Windows, macOS or Linux.

**Project Type**: CLI application, single project, extends features 001 and 002.

**Performance Goals**: 10 claims adjudicated in under 1 minute with no model call (SC-006). Lookups by key; one connection per database per run.

**Constraints**: Pricing in `Decimal`, rounded half up to 2 places. The model receives codes and descriptions only, never patient identifiers. Graph state holds plain dicts so the checkpointer can serialize it. Side effects (writing the review task) happen in a node before the interrupting node, because LangGraph re-runs the interrupting node from its start on resume. No claim data in logs. Synthetic data only.

**Scale/Scope**: tens of claims per run; reference tables up to thousands of rows.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Simplicity First | PASS | Plain functions for rules, pricing and decision; one small graph per claim; no ORM. |
| II. Three-Stage Claim Pipeline | PASS | Adjudication is its own agent with structured input (validated `ClaimRecord`) and output (`AdjudicatedClaim`); payment stays a separate agent (feature 004). |
| III. Minimal Frameworks, No Web App | PASS with note | New dependency `langgraph-checkpoint-sqlite`, part of the approved LangGraph family; needed so paused claims survive between command runs (see Complexity Tracking). LangChain stays in `llm.py`. CLI only. |
| IV. Basic Tests | PASS | Success and failure tests for rules, pricing, decision, medical review, interrupt and resume, and the command. |
| V. Code Quality | PASS | Ruff, type hints, docstrings. |
| VI. Safe Handling of Data | PASS | Synthetic seed data; every decision has a rule trace and reason codes; model sees no identifiers; databases and reports git-ignored. |

**Post-design re-check**: same result.

## Project Structure

### Documentation (this feature)

```text
specs/003-claim-adjudication/
├── spec.md
├── plan.md              # this file
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── cli.md
├── checklists/
│   └── requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
src/claims/
├── adjudication_models.py   # RuleCheck, MedicalReview, AdjudicationResult, AdjudicatedClaim, ReviewTask, AdjudicationReport (+ PaymentRecord from 004)
├── adjudication_ref.py      # read-only lookups on the eight adjudication reference tables + schema check
├── adjudication_db.py       # claims.db schema and read/write helpers (adjudications, lines, review tasks, accumulators, audit log)
├── pricing.py               # price_lines(): the formula, Decimal, half up
├── agents/
│   └── adjudication_agent.py   # evaluate_rules(), run_medical_review(), decide(), deny_all()
├── adjudication_graph.py    # per-claim graph with interrupt and checkpointer
├── adjudication_report.py   # build, save and print the adjudication report
├── adjudicate_cli.py        # `python -m claims.adjudicate_cli [run [folder] | pending | resume ...]`
├── llm.py                   # + build_medical_reviewer()
├── config.py                # + load_claims_db(), load_checkpoint_db()
└── seed_reference.py        # + adjudication tables and synthetic rows

tests/
├── test_pricing.py
├── test_adjudication_ref.py
├── test_adjudication_db.py
├── test_adjudication_agent.py
├── test_adjudication_graph.py
├── test_adjudication_report.py
└── test_adjudicate_cli.py
```

**Structure Decision**: extend the existing single package. Rules, pricing and decision live in plain modules so they are testable without LangGraph; the graph module only wires them.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| New dependency `langgraph-checkpoint-sqlite` | Pended claims must stay paused between separate command runs and resume from the same point (spec FR-009, FR-010) | `MemorySaver` loses paused claims when the process ends; re-running from scratch on resume would re-execute nodes and repeat side effects |

## Revision 2026-12-18 (feature 005)

The CLI no longer moves results between graphs. `adjudicate_cli` now runs the one agent pipeline in `src/claims/pipeline_graph.py` (`specs/005-agent-orchestration`), whose `adjudicate_claims` step runs this feature's per-claim graph unchanged.
