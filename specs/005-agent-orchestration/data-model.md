# Data Model: Agent Orchestration with Shared State

## PipelineState

`TypedDict, total=False` in `src/claims/pipeline_graph.py`. Each step returns only the keys it adds; LangGraph merges them.

| Key | Type | Written by | Read by |
|---|---|---|---|
| `folder` | str | caller | intake, report, adjudication_report |
| `stop` | `"intake"`, `"validate"` or `"adjudicate"` (default `"adjudicate"`) | caller | routing after intake and report |
| `intake_response` | `IntakeResponse` | intake (Intake Agent) | output, validate, report, select |
| `printed` | str | output (Output Agent) or report (Report Agent) | tests |
| `validation_response` | `ValidationResponse` | validate (Validation Agent) | report |
| `report`, `report_path` | `ValidationReport`, str | report (Report Agent) | select |
| `selected` | list of `ClaimRecord` | select | adjudicate_claims |
| `skipped` | list of `SkippedClaim` | select | adjudication_report |
| `adjudicated` | list of `AdjudicatedClaim` | adjudicate_claims (Adjudication and Payment Agents, per-claim graph) | adjudication_report |
| `adjudication_report`, `adjudication_report_path`, `summary` | `AdjudicationReport`, str, str | adjudication_report | caller |

## Routing

- After `intake`: stop `intake` goes to `output`, otherwise to `validate`.
- After `output`: END.
- After `report`: stop `validate` goes to END, otherwise to `select`.
- `select` -> `adjudicate_claims` -> `adjudication_report` -> END.

## Skip reasons (unchanged from spec 003)

`failed validation`, `already adjudicated`, `already pending`.

No database tables change.
