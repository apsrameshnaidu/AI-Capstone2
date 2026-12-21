# Research: Agent Orchestration with Shared State

## Decision 1: One pipeline graph with a stop point

- **Decision**: One `StateGraph(PipelineState)` with conditional edges after `intake` and `report` that read `state["stop"]`.
- **Rationale**: Every agent becomes a step of the same graph and shares one state, and each command still runs only the steps it needs.
- **Alternatives**: Three graphs coordinated by the CLI (the old design; the handoff lived outside any graph). Subgraphs added with `add_node` (would share the parent thread and checkpointer, see Decision 2).

## Decision 2: Per-claim adjudication stays a separate graph run

- **Decision**: The `adjudicate_claims` step calls `adjudicate_claim(graph, claim)` for each selected claim; the per-claim graph keeps its own checkpointer and thread ID = claim ID.
- **Rationale**: A pended claim must pause alone and be resumable by claim ID in a later process. A per-claim graph inside the pipeline thread would pause the whole pipeline.
- **Evidence**: A spike with a checkpointed inner graph invoked inside an outer node (outer graph without checkpointer, LangGraph 1.3.1) showed both inner claims pausing with `__interrupt__`, the outer run finishing, and `Command(resume=...)` on the inner graph completing the paused claim from outside the outer run. No context isolation was needed. Test `test_pended_claim_inside_pipeline_resumes_later` keeps this behavior covered.

## Decision 3: Keep `build_graph` and `build_validation_graph` as wrappers

- **Decision**: Both return the pipeline with the stop point preset.
- **Rationale**: The feature 001 and 002 commands and tests keep working with no change to their calls.
