---

description: "Task list for the Agent Orchestration with Shared State feature"
---

# Tasks: Agent Orchestration with Shared State

**Input**: Design documents from `/specs/005-agent-orchestration/`

**Prerequisites**: plan.md, spec.md, data-model.md, research.md; features 001 to 004 complete.

**Tests**: Required (spec FR-007, constitution principle 3), offline.

## Format: `[ID] [P?] [Story] Description`

- **[Story]**: US1 (one pipeline), US2 (other commands), US3 (pause and resume)

---

## Phase 1: Setup

- [X] T001 Spike: confirm a checkpointed per-claim graph invoked inside an outer node pauses alone and resumes later (research.md Decision 2)

## Phase 2: Foundational

- [X] T002 Create `src/claims/pipeline_graph.py` with `PipelineState` (data-model.md `PipelineState`) and an empty `build_pipeline_graph` signature

---

## Phase 3: User Story 1 - One pipeline runs every agent (P1)

- [X] T003 [US1] Write tests in `tests/test_pipeline_graph.py`: full run fills every state key; invalid claim skipped as "failed validation"; second run skips "already adjudicated"; empty folder
- [X] T004 [US1] Implement intake, validate, report, select, adjudicate_claims and adjudication_report steps and routing in `src/claims/pipeline_graph.py` (data-model.md "Routing"; skip logic moved from `adjudicate_cli._run`)
- [X] T005 [US1] Slim `src/claims/adjudicate_cli.py` `_run` to build and invoke the pipeline; `tests/test_adjudicate_cli.py` passes unchanged

## Phase 4: User Story 2 - The other commands use the same pipeline (P2)

- [X] T006 [US2] Write tests in `tests/test_pipeline_graph.py` for stop `intake` (only intake and output run) and stop `validate` (no adjudication keys)
- [X] T007 [US2] Add the output step and stop routing; make `build_graph` in `src/claims/graph.py` and `build_validation_graph` in `src/claims/validation_graph.py` wrappers; `tests/test_graph.py`, `tests/test_validation_graph.py`, `tests/test_cli.py` and `tests/test_validate_cli.py` pass

## Phase 5: User Story 3 - Pause and resume still work per claim (P3)

- [X] T008 [US3] Write `test_pended_claim_inside_pipeline_resumes_later` in `tests/test_pipeline_graph.py` (one claim pays, one pends; resume the pended one with `resume_claim` on a new graph instance)
- [X] T009 [US3] Fix anything the test finds (expected: no change to `src/claims/adjudication_graph.py`)

## Phase 6: Polish

- [X] T010 [P] Update `README.md` orchestration section and the specs 003 and 004 notes (appeals is now feature 006)
- [X] T011 [P] Update `.claude/skills/speckit-specify/SKILL.md` and `.claude/skills/speckit-plan/SKILL.md` for the pipeline
- [X] T012 [P] Regenerate `docs/agent-orchestration-and-state.docx` and section 4 of `docs/claims-application-workflow.docx` with updated diagrams
- [X] T013 Run `uv run pytest`, `uv run ruff check .` and `uv run ruff format --check .`
- [X] T014 Run the 100-claim end-to-end check in a scratch folder (spec SC-002)

## Dependencies & Execution Order

T001 -> T002 -> US1 (T003-T005) -> US2 (T006-T007) -> US3 (T008-T009) -> Polish. T010 to T012 can run in parallel.
