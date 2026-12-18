# Implementation Plan: Claim Reference Validation and Report

**Branch**: `002-claim-reference-validation` | **Date**: 2026-12-14 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-claim-reference-validation/spec.md`

## Summary

Extend the claim intake pipeline (feature 001) with two new agents and a reference database. The **Validation Agent** takes each validated Claim Record and compares its patient, provider and policy details with the `patientDetails`, `providerDetails` and `policyDetails` tables in SQLite. The **Report Agent** merges those results with the feature 001 field-format problems into one JSON Validation Report, prints a summary and saves the full report to a file. A LangGraph graph connects `intake -> validate -> report -> END`, and one CLI command runs it. The model name, Groq API key and claims folder (`input-folder`) come from `.env`.

Database use: the standard library `sqlite3` only. Tests and quick runs use an in-memory database (`:memory:`); normal runs use a persistent SQLite file whose path is set in `.env`. The reference tables are read-only to the application; a separate seed script creates a synthetic demo database.

Feature 001 code is reused unchanged (`run_intake`, `build_extractor`, models, validation). No existing module needs behavior changes.

## Revision 2026-12-17: JSON intake, Groq usage and labeled counts

Spec changes covered: spec 001 FR-013 (JSON claim files are read without the AI model, already built), spec 002 FR-001 (claims folder comes from the `input-folder` setting, already built) and spec 002 FR-018 (report and console state whether the Groq API was used, and show labeled claim counts, to build). Stack unchanged: Python, LangChain with Groq for free-text files only, LangGraph wiring, `sqlite3` in memory for tests and as a file for runs. The model name, Groq API key and `input-folder` come from `.env`; the model settings are optional when every claim file is JSON.

Design for FR-018, kept to the smallest change:

1. **Read method on intake** (`src/claims/models.py`, `src/claims/agents/intake_agent.py`): add `read_method: "json" | "groq" | None` to `IntakeInfo`. `process_file` sets `json` when `parse_json_claim` succeeds and `groq` when the extractor is called (success or failure, since the call was made); it stays `None` when the file could not be read, was empty, or had no model to send it to. `validate_extraction` and `invalid_record` take it as an optional argument. Feature 001 output shows the field too, which is harmless.
2. **Report fields** (`src/claims/validation_models.py`, `src/claims/agents/report_agent.py`): `ClaimReportEntry.read_method` copied from `intake.read_method`; `ValidationReport.groq_api_used` (bool) and `groq_calls` (int, count of entries with `read_method == "groq"`), both computed in `build_report`.
3. **Console summary** (`report_agent._summary`): replace the first line with labeled lines `Total claims: n`, `Valid claims: n`, `Invalid claims: n`, `Fields: v valid, i invalid`, then `Groq API used: no` or `Groq API used: yes (g of n files)`. The list of invalid claims gets the header `Invalid claim details:` so it does not clash with the `Invalid claims:` count. Last line stays `Report saved: <path>`.
4. **Tests** (`tests/test_report_agent.py`, `tests/test_intake_agent.py`, `tests/test_validate_cli.py`): JSON-only run reports `Groq API used: no` and `groq_calls` 0; a mixed run with a fake extractor reports `yes (1 of 2 files)` and matching report fields; existing assertions on the old first line updated.

No new module, dependency or agent. Constitution check unchanged (all PASS): the Groq call becomes rarer, and no key or claim content is printed.

## Technical Context

**Language/Version**: Python 3.11+ (local machine has 3.13)

**Primary Dependencies**: `langchain` and `langchain-groq` (Groq-hosted model, structured output, via feature 001's `llm.py`), `langgraph` (graph wiring), `python-dotenv` (`.env`), Pydantic (comes with LangChain; report models). No new third-party dependency: SQLite comes from the standard library `sqlite3`.

**Storage**: SQLite through `sqlite3`. In-memory database (`:memory:`) for tests; persistent database file for runs (default `data/reference.db`, configurable as `reference-db` in `.env`). Three tables: `patientDetails`, `providerDetails`, `policyDetails`. The saved report is a JSON file in a reports folder (default `reports/`, configurable as `reports-folder` in `.env`).

**Testing**: `pytest`. The LLM is replaced by a fake extractor; the database is an in-memory SQLite seeded per test; report files are written to `tmp_path`. Runs offline.

**Target Platform**: Local command line on Windows, macOS or Linux.

**Project Type**: CLI application (single project, extends feature 001).

**Performance Goals**: 10 claim files validated and reported in under 1 minute with up to 1,000 rows per table (SC-005). Lookups use the primary key or an index; the database is opened once per run.

**Constraints**: Reference tables are read-only to the application (FR-011), opened with a read-only connection for file databases. All queries use parameters, never string-built SQL. The Validation Agent is plain code, with no LLM call. No web app. Synthetic data only. Claim contents are never written to logs; the saved report is the only file that holds claim values (FR-014). Groq key read from `.env` only and never printed.

**Scale/Scope**: Tens of claim files and up to thousands of reference rows per run. Two new agents, one new graph, one new CLI command.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Simplicity First | PASS | Standard library `sqlite3`, plain functions for lookup and comparison, no ORM, no new dependency. |
| II. Three-Stage Claim Pipeline | PASS | Builds on stage one (intake). The Validation Agent and Report Agent each have one input and one output, hand off structured data and run alone. Adjudication and payment stay out of scope. |
| III. Minimal Frameworks, No Web App | PASS | LangChain and LangGraph only (constitution 1.1.0); LangChain stays in `llm.py`, LangGraph in the graph module. No ORM, no web server. |
| IV. Basic Tests for Every Feature | PASS | Tests for lookup and comparison, the Validation Agent, the Report Agent, the graph and the CLI, each with a success and a failure case; in-memory database, fake extractor. |
| V. Code Quality | PASS | Ruff lint and format, type hints, docstrings. |
| VI. Safe Handling of Data | PASS | Synthetic seed data only; `.env` and real databases ignored by git; no claim data in logs; every result records its reason. |

**Post-design re-check**: Same result. The design adds no framework code beyond the graph module, and the one new storage dependency is the standard library.

## Project Structure

### Documentation (this feature)

```text
specs/002-claim-reference-validation/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── cli.md           # Command-line contract and report file contract
│   └── agents.md        # Agent, repository and graph interfaces
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
src/claims/
├── (feature 001 modules, unchanged)
├── reference_db.py          # sqlite3 connect (file read-only or :memory:), table check, lookups
├── seed_reference.py        # creates the schema and inserts synthetic demo rows (`python -m claims.seed_reference`)
├── compare.py               # plain comparison rules: text, number, date, boolean
├── validation_models.py     # FieldResult, SectionResult, ClaimReportEntry, ValidationReport, ValidationResponse
├── agents/
│   ├── validation_agent.py  # Validation Agent: IntakeResponse + connection -> ValidationResponse
│   └── report_agent.py      # Report Agent: ValidationResponse -> report dict, saved file, printed summary
├── validation_graph.py      # LangGraph: intake -> validate -> report -> END
└── validate_cli.py          # `python -m claims.validate_cli [folder]`

data/
└── .gitkeep                 # persistent database file (reference.db) lives here, git-ignored

reports/                     # saved report files, git-ignored

tests/
├── test_reference_db.py
├── test_compare.py
├── test_validation_agent.py
├── test_report_agent.py
├── test_validation_graph.py
└── test_validate_cli.py
```

Also: `config.py` gains `load_reference_db()` and `load_reports_folder()` (both read `.env`); `.gitignore` gains `data/*.db`, `reports/`.

**Structure Decision**: Extend the feature 001 single project and `src/` layout. Agents receive their dependencies (the database connection, the clock and the writer) as arguments, so each is testable alone, and the graph only wires them together. Feature 001's CLI and graph stay as they are; this feature adds its own graph and command.

## Complexity Tracking

No violations.
