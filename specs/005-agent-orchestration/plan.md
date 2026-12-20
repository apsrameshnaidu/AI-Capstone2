# Implementation Plan: Agent Orchestration with Shared State

**Branch**: `005-agent-orchestration` | **Date**: 2026-12-18 | **Spec**: `specs/005-agent-orchestration/spec.md`

## Summary

Add `src/claims/pipeline_graph.py` with `build_pipeline_graph(...)`: one LangGraph pipeline over all agents with a shared `PipelineState` and a stop point. Turn `build_graph` and `build_validation_graph` into wrappers. Slim `adjudicate_cli._run` to building and invoking the pipeline. The per-claim adjudication graph, agents, databases and outputs do not change.

## Technical Context

- Python 3.11, LangGraph 1.3.1, Pydantic, sqlite3, pytest, ruff.
- Inputs injected into `build_pipeline_graph`: extractor, reference connection, reports folder, reference database label, write function; for stop `adjudicate` also claims connection, medical reviewer, checkpointer and remittances folder.

## Constitution Check

- Agents stay plain functions; LangGraph only wires them (principle 1): pass.
- No change to rules, pricing or model use (principle 2): pass.
- Offline tests for every story (principle 3): pass.
- No new data or secrets (principle 4); no payment change (principle 5): pass.

## Project Structure

```
src/claims/pipeline_graph.py        new: PipelineState, build_pipeline_graph
src/claims/graph.py                 wrapper (stop = intake)
src/claims/validation_graph.py      wrapper (stop = validate)
src/claims/adjudicate_cli.py        _run builds and invokes the pipeline
src/claims/adjudication_graph.py    unchanged (per-claim graph, adjudicate_claim, resume_claim)
tests/test_pipeline_graph.py        new
```

## Complexity Tracking

None. Research Decision 2 explains why per-claim adjudication stays a separate graph run.
