---

description: "Task list for the Claim Adjudication feature"
---

# Tasks: Claim Adjudication

**Input**: Design documents from `/specs/003-claim-adjudication/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md. Features 001 and 002 code is reused unchanged.

**Tests**: Required (spec FR-015, constitution IV): each part gets a success test and at least one failure test, offline, with in-memory databases, a fake medical reviewer and `MemorySaver`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on unfinished tasks)
- **[Story]**: US1 (price and decide), US2 (pend and resume), US3 (medical review), US4 (end-to-end command)

---

## Phase 1: Setup

- [X] T001 Add `langgraph-checkpoint-sqlite` to `pyproject.toml` dependencies with `uv add langgraph-checkpoint-sqlite`, and regenerate `requirements.txt` with `uv export --no-hashes --no-dev -o requirements.txt` if that file is generated that way
- [X] T002 [P] Add `data/claims.db`, `data/checkpoints.db` and `remittances/` to `.gitignore` (claim data)

---

## Phase 2: Foundational

- [X] T003 [P] Write tests in `tests/test_config.py` for `load_claims_db()` (default `data/claims.db`, `.env` key `claims-db`) and `load_checkpoint_db()` (default `data/checkpoints.db`, key `checkpoint-db`), then add both to `src/claims/config.py` using `_path_setting` (contracts/cli.md Settings)
- [X] T004 [P] Create `src/claims/adjudication_models.py` with `RuleCheck`, `MedicalReview`, `AdjudicationResult`, `AdjudicatedClaim`, `PendingClaim`, `SkippedClaim` and `AdjudicationReport` (data-model.md `RuleCheck.*`, `MedicalReview.*`, `AdjudicationResult.*`, `AdjudicatedClaim.*`, `AdjudicationReport.*`; `AdjudicationResult.payment` and `remittance_file` default None for feature 004)
- [X] T005 Extend `src/claims/seed_reference.py`: add the eight adjudication tables to `SCHEMA` (data-model.md "Reference tables") and a `seed_adjudication_data(conn)` with synthetic rows (diagnosis codes incl. one non-billable header code; procedure codes for office visit, lab, diagnostic, imaging and surgery; consistency rules; INR and USD fee schedules; benefits for the three demo plans incl. a prior-auth category, a not-covered category and 0% out-of-network coverage; one exclusion; reason codes; the ten `decisionRules` rows from data-model.md "Rules"); call it from `main()`. Extend `tests/test_seed_reference.py` to check the new tables exist and are populated
- [X] T006 Write `tests/test_adjudication_ref.py` (success and failure) then create `src/claims/adjudication_ref.py`: `check_adjudication_schema(conn)` raising `ReferenceDbError` naming the missing table with the seed hint; lookups `diagnosis(conn, code)`, `procedure(conn, system, code)`, `consistency_prefixes(conn, code)`, `fee(conn, system, code, currency)`, `benefit(conn, plan, category)`, `exclusion(conn, plan, code)`, `decision_rule(conn, rule_id)`, `reason_description(conn, code)`; parameterized SQL only
- [X] T007 Write `tests/test_adjudication_db.py` then create `src/claims/adjudication_db.py`: `connect_claims_db(path)` creating the tables (data-model.md "Operational tables", `adjudications.outcome` CHECK in pay/reject) with `check_same_thread=False`; `is_final(conn, claim_id)`, `open_review(conn, ...)`, `open_review_task(conn, claim_id)`, `list_open_reviews(conn)`, `resolve_review(conn, ...)`, `deductible_used(conn, policy, year)`, `add_deductible(conn, policy, year, amount)`, `record_final(conn, adjudicated)`, `audit(conn, claim_id, step, actor, detail)`

**Checkpoint**: config, models, reference lookups and claims.db helpers tested

---

## Phase 3: User Story 1 - Price and decide clean claims (P1) MVP

**Goal**: rules, pricing and pay/reject decision with no model and no pause.

**Independent Test**: prepared `ClaimRecord`s against an in-memory seeded reference database; check amounts to the cent and outcomes.

- [X] T008 [P] [US1] Write `tests/test_pricing.py`: corrected example (1,500 deductible, 10% copay, lines 1,100 and 950 allowed: line 1 deductible 1,100 copay 0 paid 0; line 2 deductible 400 copay 55 paid 495), CO-45 when billed above rate, PR-1 and PR-2 codes, out-of-network share, deductible already used up, denied lines all 0, half-up rounding, reviewer-approved line with no rate uses billed
- [X] T009 [US1] Create `src/claims/pricing.py` with `price_lines(lines, *, rates, deductible_remaining, copay_pct, in_network, oon_pct_by_line, denied)` returning per-line `Adjudication` and the remaining deductible, using `Decimal` and `ROUND_HALF_UP` (data-model.md "Line pricing"; spec FR-004). Make T008 pass
- [X] T010 [P] [US1] Write `tests/test_adjudication_agent.py` rules and decision tests: clean claim pays; unknown diagnosis denies the line (CO-16); excluded line denied (CO-96) while another line pays; not covered (CO-204); every line denied rejects; out-of-network with 0% denies; rule effect read from `decisionRules` (changing a row to `pend` changes the outcome)
- [X] T011 [US1] Create `src/claims/agents/adjudication_agent.py`: `evaluate_rules(claim, ref_conn) -> list[RuleCheck]` (line rules in data-model.md order, claim rules `AMOUNT_LIMIT` and `SETTLEMENT_MODE`, borderline `DX_PROCEDURE_MATCH` returned as checks needing review), `price_claim(claim, checks, ref_conn, claims_conn, *, accept_billed=False)` filling line `adjudication`, `totals` and the remaining deductible, `decide(checks, claim) -> outcome` (spec FR-006) and `deny_all(claim, checks, ref_conn)` for reviewer reject. Make T010 pass

**Checkpoint**: `uv run pytest tests/test_pricing.py tests/test_adjudication_agent.py` passes

---

## Phase 4: User Story 2 - Pend and resume (P1)

**Goal**: pended claims pause with `interrupt()` and resume with pay or reject.

**Independent Test**: graph with `MemorySaver` and in-memory databases; pend, list, resume pay, resume reject, resume when not pending.

- [X] T012 [P] [US2] Write `tests/test_adjudication_graph.py`: clean claim runs to pay and is recorded final with accumulator updated; prior-auth claim stops as pend with an open review task and no final row; resume pay re-prices with current deductible, `decided_by` reviewer, task resolved; resume reject denies every line with CO-197; amount over 50,000 pends with "amount over review limit"; reviewer pay on a line with no fee rate uses billed
- [X] T013 [US2] Create `src/claims/adjudication_graph.py`: `build_adjudication_graph(ref_conn, claims_conn, reviewer, checkpointer)` with nodes `adjudicate` (evaluate, price and decide in one node; plan revised for simplicity), `open_review`, `review` (calls `interrupt(payload)` with claim ID, pend reasons and proposed plan paid only), `apply_review`, `settle` and `remit` (pass-through until feature 004), `record`; state holds plain dicts; `adjudicate_claim(graph, claim) -> dict` and `resume_claim(graph, claim_id, decision, note, reviewer, payee=None) -> dict` helpers using `thread_id` = claim ID. Make T012 pass

**Checkpoint**: pause and resume work with `MemorySaver`

---

## Phase 5: User Story 3 - Medical review (P2)

**Goal**: borderline diagnosis and procedure pairs go to the model; only a confident consistent answer clears them.

**Independent Test**: fake reviewers returning consistent 0.9, inconsistent, consistent 0.5, raising; and `reviewer=None`.

- [X] T014 [P] [US3] Add medical review tests to `tests/test_adjudication_agent.py`: no call when diagnoses match (method `rules`); consistent 0.9 clears (method `groq`); inconsistent or 0.5 pends with concerns; exception pends and counts as `groq`; `None` reviewer pends with "medical review needs a person" (method `human`); the request passed to the reviewer has codes and descriptions only (no patient name, ID or date of birth); a fake that always says consistent 1.0 never changes a reject or a deny (SC-004)
- [X] T015 [US3] Add `run_medical_review(claim, checks, ref_conn, reviewer) -> MedicalReview` to `src/claims/agents/adjudication_agent.py` and call it from the graph's `evaluate` node; add `MedicalReviewAnswer` (consistent, concerns, confidence) and `MedicalReviewRequest` (procedure code and description, diagnosis codes and descriptions) to `src/claims/adjudication_models.py`. Make T014 pass
- [X] T016 [US3] Add `build_medical_reviewer(model, api_key)` to `src/claims/llm.py`: `ChatGroq` with `with_structured_output(MedicalReviewAnswer, method="json_schema")`, temperature 0, a system prompt that asks only about clinical consistency of the given codes and says the data is synthetic; no test calls the live model

**Checkpoint**: medical review behaves per spec FR-008 with fakes

---

## Phase 6: User Story 4 - End-to-end command (P2)

**Goal**: one command validates and adjudicates, plus `pending` and `resume`.

**Independent Test**: temporary folder of synthetic JSON claims, temporary reference, claims and checkpoint databases; check console, report and exit codes.

- [X] T017 [P] [US4] Write `tests/test_adjudication_report.py`: `build_adjudication_report` totals (claims, pay, pend, reject, skipped), plan paid per currency (pay only), Groq usage; `save_adjudication_report` never overwrites; summary text matches contracts/cli.md (blocks omitted when empty, `Plan paid: none`)
- [X] T018 [US4] Create `src/claims/adjudication_report.py` with `build_adjudication_report`, `save_adjudication_report` (`adjudication-report-<stamp>.json`, clash suffix) and `adjudication_summary`. Make T017 pass
- [X] T019 [P] [US4] Write `tests/test_adjudicate_cli.py`: `run` on a JSON claims folder prints validation and adjudication summaries and saves both reports; invalid claim skipped as "failed validation"; second run skips as "already adjudicated" and does not change plan paid; `pending` lists a pended claim; `resume` pay and reject; resume of a non-pending claim exits 4; missing folder exits 1; reference database without adjudication tables exits 3 with the seed hint
- [X] T020 [US4] Create `src/claims/adjudicate_cli.py` per contracts/cli.md: subcommands `run` (default), `pending`, `resume`; run the feature 002 validation graph, pick valid claims by report entry status, skip final and pending claims, adjudicate the rest with `SqliteSaver` on `load_checkpoint_db()`, build the reviewer with `load_settings()` or use None with a stderr note, print and save the report. Make T019 pass

**Checkpoint**: `uv run python -m claims.adjudicate_cli` works end to end

---

## Phase 7: Polish

- [X] T021 [P] Add an "Adjudication" section to `README.md`: seed with `--force`, run, pending, resume, new `.env` keys, exit codes, note that reports, `claims.db`, `checkpoints.db` hold synthetic claim data and are git-ignored, and that rules and reason codes are illustrative
- [X] T022 [P] Check no new module logs claim values (`src/claims/adjudication_*.py`, `pricing.py`, `agents/adjudication_agent.py`, `adjudicate_cli.py`); only IDs, amounts and rule reasons are printed (FR-014)
- [X] T023 Run `uv run ruff format .`, `uv run ruff check .` and `uv run pytest`; fix every issue
- [X] T024 Run quickstart.md steps 1 to 4 on the `input-folder` claims (synthetic JSON) and confirm the corrected example amounts for `CLM-2026-00001`

---

## Dependencies & Execution Order

- Setup (T001, T002) first. Foundational: T003, T004 in parallel; T005 before T006 (tests seed the new tables); T004 before T007.
- US1 needs T004 to T007. T008 before T009; T010 before T011; T009 before T011.
- US2 needs US1. T012 before T013.
- US3 needs T011 and T013 (graph calls the review). T014 before T015; T016 any time after T015.
- US4 needs US2 (and US3 for the reviewer wiring). T017 before T018; T019 before T020.
- Polish last.

## Parallel Example

```bash
Task: "T003 config loaders and tests"
Task: "T004 adjudication models"
Task: "T008 pricing tests"   # after Foundational
Task: "T010 rules and decision tests"
```

## Implementation Strategy

1. Setup and Foundational.
2. US1 (MVP): rules, pricing and pay/reject, tested without LangGraph.
3. US2: interrupt and resume.
4. US3: medical review with fakes, then the Groq builder.
5. US4: command, report, pending and resume.
6. Polish, then feature 004 (settlement and remittance) fills the `settle` and `remit` nodes.

## Notes

- All seed data and fixtures are synthetic; never add real member data or PHI.
- The AI model never decides pay or reject and never computes amounts.
- Reference tables are read-only; only the seed script writes them.
