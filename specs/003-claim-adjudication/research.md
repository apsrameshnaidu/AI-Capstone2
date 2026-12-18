# Research: Claim Adjudication

## 1. One graph run per claim

- **Decision**: Compile one adjudication graph and invoke it once per valid claim, with `thread_id` = claim ID.
- **Rationale**: An interrupt pauses one thread. Per-claim threads let one claim wait for a reviewer while the rest finish, and make `resume <claim_id>` a direct lookup.
- **Alternatives**: one graph run for the whole batch with fan-out (`Send`): an interrupt in one branch pauses the whole run, which blocks the other claims.

## 2. Interrupt and checkpointer

- **Decision**: `langgraph.types.interrupt(payload)` inside a `review` node; resume with `Command(resume={...})`. Checkpointer: `SqliteSaver(sqlite3.connect(path, check_same_thread=False))` for runs, `MemorySaver` for tests.
- **Rationale**: interrupts need a checkpointer; a file-backed one keeps paused claims across command runs.
- **Gotcha**: on resume LangGraph re-runs the interrupting node from its start. The review task is therefore written in a separate `open_review` node before `review`, and `review` itself has no side effects before `interrupt()`.
- **State**: plain dicts (`ClaimRecord.model_dump()`), so serialization does not depend on Pydantic support in the serializer.

## 3. Pricing arithmetic

- **Decision**: `decimal.Decimal`, quantized to `0.01` with `ROUND_HALF_UP` after each step; converted to float only when written to the models.
- **Rationale**: float rounding would break "to the cent" checks (SC-001, SC-002).
- **Order**: lines in line-number order; the deductible remaining is reduced after each line.
- **Out of network**: `plan_paid = round((allowed − deductible − copay) × oon_pct / 100)`; `patient = allowed − plan_paid`.

## 4. Where the starting deductible comes from

- **Decision**: `policyDetails.deductible_remaining` minus `accumulators.deductible_used` for the policy and the service year, floored at 0. The accumulator is updated only on a final pay.
- **Rationale**: the reference table is read-only (feature 002 FR-011), so usage is tracked in `claims.db`.

## 5. Rule effects as data

- **Decision**: a `decisionRules` table maps rule ID to effect (`deny_line`, `pend`, `reject_claim`) and reason code; the code looks effects up instead of hard-coding them.
- **Rationale**: spec FR-003; lets a demo show a rule moved from pend to deny without code changes.

## 6. Medical review with the model

- **Decision**: `build_medical_reviewer(model, api_key)` in `llm.py` returns a function `(procedure, diagnoses) -> MedicalReviewAnswer(consistent, concerns, confidence)` using structured output (`json_schema`, temperature 0). The request has codes and descriptions only.
- **Rationale**: keeps LangChain in one module (constitution III) and keeps identifiers away from the model (constitution VI).
- **Threshold**: confidence ≥ 0.8 and consistent clears the rule; anything else pends. A failed call pends and counts as Groq used.

## 7. Reason codes

- **Decision**: CO-11, CO-16, CO-45, CO-50, CO-96, CO-197, CO-204, PR-1, PR-2 with short descriptions in `adjustmentReasonCodes`.
- **Note**: chosen to look like common claim adjustment codes; descriptions are written for this project and not checked against an official code list. Not a compliance claim.

## 8. Running the validation first

- **Decision**: the adjudication command builds and invokes the feature 002 validation graph, then adjudicates claims whose report entry status is `valid`.
- **Rationale**: reuses existing code unchanged and keeps one command for the user (spec FR-013).

## 9. Existing reference database files

- **Decision**: the seed script creates the eight new tables along with the old ones. An existing `data/reference.db` without them makes the command stop with exit 3 and the message to re-run `claims.seed_reference --force`.
- **Rationale**: no migrations for a demo database; the error names the fix.
