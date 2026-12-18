---

description: "Task list for the Claim Payment (settlement and remittance) feature"
---

# Tasks: Claim Payment (Settlement and Remittance)

**Input**: Design documents from `/specs/004-claim-payment/`

**Prerequisites**: plan.md, spec.md, data-model.md, quickstart.md; feature 003 complete (graph with pass-through `settle` and `remit` nodes).

**Tests**: Required (spec FR-010, constitution IV), offline.

## Format: `[ID] [P?] [Story] Description`

- **[Story]**: US1 (settle), US2 (remittance), US3 (run output)

---

## Phase 1: Setup

- [X] T001 Write a test in `tests/test_config.py` for `load_remittances_folder()` (default `remittances`, `.env` key `remittances-folder`, variable `CLAIMS_REMITTANCES_FOLDER`), then add it to `src/claims/config.py`

## Phase 2: Foundational

- [X] T002 Add `PaymentRecord` to `src/claims/adjudication_models.py` (data-model.md `PaymentRecord.*`) and type `AdjudicationResult.payment` with it
- [X] T003 Add `payments` and `remittances` tables to `src/claims/adjudication_db.py` (data-model.md "Tables") and store them in `record_final`; extend `tests/test_adjudication_db.py`

---

## Phase 3: User Story 1 - Settle paid claims (P1)

- [X] T004 [P] [US1] Write `tests/test_payment_agent.py` settlement tests: cashless pays provider (provider ID), reimbursement pays member (patient ID), amount equals total plan paid, 0 gives `no_payment_due`, reject gives no payment, reviewer payee overrides an unknown mode, unknown mode with no payee raises `PayeeRequired`
- [X] T005 [US1] Create `src/claims/agents/payment_agent.py` with `settle(adjudicated, payee_override=None, now=...) -> PaymentRecord | None` and `PayeeRequired` (spec FR-002, FR-003). Make T004 pass

## Phase 4: User Story 2 - Remittance advice (P1)

- [X] T006 [P] [US2] Add remittance tests to `tests/test_payment_agent.py`: pay remittance content (payee, payment ID, lines with reason code descriptions, totals, `document` label not X12), reject remittance (no payment, plan paid 0), unknown code gets "unknown reason code", second save does not overwrite
- [X] T007 [US2] Add `build_remittance(adjudicated, ref_conn) -> dict` and `save_remittance(remittance, folder) -> Path` to `src/claims/agents/payment_agent.py` (data-model.md "Remittance advice"; spec FR-004, FR-005, FR-009). Make T006 pass

## Phase 5: User Story 3 - Wire into the graph and run output (P2)

- [X] T008 [P] [US3] Extend `tests/test_adjudication_graph.py`: paid claim gets a payment record and remittance file and both are stored in `claims.db`; rejected claim gets a remittance and no payment; claim pended for `SETTLEMENT_MODE` resumed with pay and payee member pays the member; resume pay without payee for that claim is refused (raises) and leaves the claim pending
- [X] T009 [US3] Replace the pass-through `settle` and `remit` nodes in `src/claims/adjudication_graph.py` with calls to the Payment Agent; pass the remittances folder into `build_adjudication_graph`; `resume_claim` checks for `SETTLEMENT_MODE` and missing payee before resuming. Make T008 pass
- [X] T010 [P] [US3] Extend `tests/test_adjudication_report.py` and `tests/test_adjudicate_cli.py`: summary shows `Payments: <n> instructed, <m> no payment due` and `Remittances: <folder>`; `resume --payee` works and its absence exits 4 when required
- [X] T011 [US3] Update `src/claims/adjudication_report.py` (payments line, remittances folder) and `src/claims/adjudicate_cli.py` (`--payee`, remittances folder from config, exit 4 on `PayeeRequired`); update `specs/003-claim-adjudication/contracts/cli.md` console example with the two new lines. Make T010 pass

## Phase 6: Polish

- [X] T012 [P] Extend the README "Adjudication" section with settlement, remittance files, `remittances-folder`, and the note that payments are instructions only and remittances are a simplified format (not X12 835)
- [X] T013 Run `uv run ruff format .`, `uv run ruff check .`, `uv run pytest`; fix every issue
- [X] T014 Run quickstart.md steps 1 to 3 and confirm the remittance for `CLM-2026-00001`

## Dependencies & Execution Order

- T001 to T003 first. US1 (T004, T005) and US2 (T006, T007) can run in parallel. US3 needs both. Polish last.
