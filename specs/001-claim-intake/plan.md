# Implementation Plan: Claim Intake Agents

**Branch**: `001-claim-intake` | **Date**: 2026-12-10 (revised for spec FR-002 wording) | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-claim-intake/spec.md`

## Summary

Build two agents connected in a LangGraph graph. The **Intake Agent** reads every `.md` claim file in a folder, uses an LLM (through LangChain structured output) to extract the claim fields, then validates the result in plain Python and returns an Intake Response. The **Output Agent** receives that response from the graph state and prints each claim as indented JSON plus a summary. The model name and Groq API key come from `.env`; the model is served by Groq. A single CLI command runs the graph.

## Technical Context

**Language/Version**: Python 3.11+ (local machine has 3.13)

**Primary Dependencies**: `langchain` and `langchain-groq` (`ChatGroq` for the Groq-hosted model, with structured output), `langgraph` (graph that connects the two agents), `python-dotenv` (reads `.env`). Pydantic comes with LangChain and is used for the data models.

**Storage**: None. Reads `.md` files from a folder; output goes to stdout.

**Testing**: `pytest`. The LLM is replaced by a fake extractor function, so tests run offline.

**Target Platform**: Local command line on Windows, macOS or Linux.

**Project Type**: CLI application (single project).

**Performance Goals**: 10 claim files processed and printed in under 1 minute (SC-004). Files are processed one at a time; no concurrency needed at this size.

**Constraints**: No web app. No real PHI; synthetic claims only. Claim contents are never written to logs. Groq API key read from `.env` (`groq-api-key`) only, never printed. Each `.md` file is read whole and becomes exactly one record; the input folder is read-only (no `.md` file is created, split or modified) (spec FR-002).

**Scale/Scope**: Tens of claim files per run. Two agents, one graph, one CLI command.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Simple Agentic Pipeline | PASS | Two small agent modules, each with one input and one output, run in order by the graph. |
| II. Minimal Frameworks, No Web App | PASS | No web app. LangChain and LangGraph are the approved frameworks (constitution 1.1.0); framework code is limited to `llm.py` and `graph.py`. |
| III. Basic Tests for Every Feature | PASS | Unit tests per agent plus one graph test; LLM is faked. |
| IV. Code Quality | PASS | Ruff lint and format, type hints, module docstrings. |
| V. Safe Handling of Claim Data | PASS | Synthetic sample files only; no claim data in logs; `.env` not committed; validation problems recorded per claim. |

**Post-design re-check**: Same result. The design keeps LangChain use to one place (`llm.py`) and LangGraph to one place (`graph.py`), so agents stay plain Python and testable without either.

## Project Structure

### Documentation (this feature)

```text
specs/001-claim-intake/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   ├── cli.md           # Command-line contract
│   └── agents.md        # Agent inputs/outputs and graph state
└── tasks.md             # Phase 2 output (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
pyproject.toml               # dependencies, ruff and pytest config
src/claims/
├── __init__.py
├── config.py                # load model and groq-api-key from .env
├── models.py                # ClaimExtraction, ClaimRecord, IntakeResponse (Pydantic)
├── llm.py                   # build the LangChain extractor (structured output)
├── validation.py            # required-field and value checks (plain Python)
├── agents/
│   ├── __init__.py
│   ├── intake_agent.py      # Intake Agent: folder -> IntakeResponse
│   └── output_agent.py      # Output Agent: IntakeResponse -> printed text
├── graph.py                 # LangGraph: intake -> output -> END
└── cli.py                   # `python -m claims.cli [folder]` (default documents/claims_intake)

documents/claims_intake/     # default input folder: synthetic .md claim files (valid + invalid)

tests/
├── fixtures/                # small .md files for tests
├── test_validation.py
├── test_intake_agent.py
├── test_output_agent.py
└── test_graph.py
```

**Structure Decision**: Single CLI project with a `src/` layout. Agents receive their dependencies (the extractor function, the print function) as arguments, so each agent can be tested alone and the graph only wires them together.

## Complexity Tracking

No violations. (The earlier LangChain/LangGraph exception was resolved by constitution amendment 1.1.0.)
