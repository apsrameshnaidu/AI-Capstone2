# Feature Specification: Agent Orchestration with Shared State

**Feature Branch**: `005-agent-orchestration`

**Created**: 2026-12-18

**Status**: Draft

**Input**: User description: "Standard agent orchestration should be maintained between all agents. Agents should share the state between them."

**Depends on**: features 001 to 004.

## Overview

Today the six agents run in three separate LangGraph graphs, and `adjudicate_cli` moves results from the validation graph to the adjudication graph by hand. This feature puts every agent into **one pipeline graph with one shared state**. Each agent reads what earlier agents wrote to the state and adds its own result. The CLIs only build the pipeline, say where it stops, and run it.

Per-claim adjudication keeps its own thread (thread ID = claim ID) so a pended claim still pauses on its own and `resume` still targets one claim.

This is a refactor: outputs, reports, files, database rows and exit codes stay the same.

## Clarifications

### Session 2026-12-18

- Q: How far should the merge go? → A: One pipeline for every command. `claims.cli` stops after intake and output, `validate_cli` stops after the validation report, `adjudicate_cli` runs to the end.
- Q: Should per-claim adjudication become plain steps of the pipeline? → A: No. It stays the existing per-claim graph, run by one pipeline step for each selected claim, so one pended claim never pauses the whole run.
- Q: Feature number for appeals? → A: Appeals moves from 005 to 006.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One pipeline runs every agent (Priority: P1)

`adjudicate_cli` runs a single pipeline: intake, validate, report, select, adjudicate claims, adjudication report. All results are in one shared state.

**Independent Test**: Run the pipeline on a folder with fakes and in-memory databases and check the final state holds the intake response, validation response, report, selected and skipped claims, adjudicated claims and adjudication report.

**Acceptance Scenarios**:

1. **Given** a folder with one valid and one invalid claim, **When** the pipeline runs to the end, **Then** the valid claim is adjudicated, the invalid one is skipped as "failed validation", and both reports are saved.
2. **Given** a second run on the same folder, **When** the pipeline runs, **Then** final claims are skipped as "already adjudicated" and pended claims as "already pending".

### User Story 2 - The other commands use the same pipeline (Priority: P2)

`claims.cli` and `validate_cli` run the same pipeline with an earlier stop point.

**Independent Test**: Run the pipeline with stop `intake` and with stop `validate`; check that only the expected steps ran and the printed output is unchanged.

**Acceptance Scenarios**:

1. **Given** stop `intake`, **When** the pipeline runs, **Then** only intake and output run and the claims are printed as JSON.
2. **Given** stop `validate`, **When** the pipeline runs, **Then** intake, validate and report run and nothing is adjudicated.

### User Story 3 - Pause and resume still work per claim (Priority: P3)

**Independent Test**: Run the pipeline on a claim that pends; then resume it with `resume_claim` on a new graph instance.

**Acceptance Scenarios**:

1. **Given** two claims where one pends, **When** the pipeline runs, **Then** the other claim still finishes and the pended claim waits with an open review task.
2. **Given** the pended claim, **When** it is resumed with pay, **Then** it is paid, settled, remitted and recorded.

### Edge Cases

- A folder with no valid claims: the adjudication report has zero claims and every claim is skipped.
- Missing reference or adjudication tables: same exit code 3 as today.
- Stop `intake` or `validate` must not need `claims.db`, the checkpointer or the medical reviewer.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST provide one pipeline graph whose steps are the agents: intake, output, validate, report, select, adjudicate claims and adjudication report.
- **FR-002**: All steps MUST share one state (`PipelineState`, data-model.md); each step returns only the keys it adds.
- **FR-003**: The pipeline MUST accept a stop point (`intake`, `validate`, `adjudicate`) and route on it.
- **FR-004**: The claim selection and skip reasons MUST move from `adjudicate_cli` into the `select` step without change.
- **FR-005**: Each selected claim MUST still run in the per-claim adjudication graph with thread ID = claim ID.
- **FR-006**: `claims.cli`, `validate_cli` and `adjudicate_cli` MUST use the pipeline and keep their arguments, printed output, files and exit codes.
- **FR-007**: Tests MUST stay offline (fakes, in-memory databases, MemorySaver).

### Key Entities

- **PipelineState**: the shared state (data-model.md).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All existing tests pass unchanged or with only import or setup changes.
- **SC-002**: On the 100-claim sample folder a fresh run still gives 80 valid and 20 invalid; 57 pay, 21 pend, 2 reject; plan paid INR 276,042.40; 47 payments instructed and 10 no payment due.
- **SC-003**: The CLIs contain no agent calls and no graph-to-graph handoff code.

## Assumptions

- The pipeline itself is not checkpointed; only per-claim adjudication state is saved.
