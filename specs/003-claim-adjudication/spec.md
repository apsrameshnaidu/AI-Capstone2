# Feature Specification: Claim Adjudication

**Feature Branch**: `003-claim-adjudication`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "Add a new agent to the existing agent orchestration which takes valid claims and does the adjudication process, which includes automated rule verification (rules engines validate diagnosis), medical and policy review, payment determination (price calculation, allowed amount, etc.), settlement, remittance and appeals. After completing these steps the final output should be pay, pend or reject." Design reference: `docs/claim-adjudication-plan.docx`.

**Scope note**: This feature covers rule verification, medical and policy review, payment determination (pricing) and the pay, pend or reject decision, including the pause for human review. Settlement and remittance are feature 004 (`specs/004-claim-payment`). Appeals are a later feature (006; originally numbered 005) and are out of scope here.

## Overview

Claim adjudication is the second stage of the claims pipeline (constitution principle II). It takes the claims that passed intake and reference validation (features 001 and 002) and decides, for each one, whether the plan pays, a person must review it, or it is rejected.

For each valid claim the **Adjudication Agent**:

1. Checks every line against the adjudication rules (diagnosis codes, coverage, exclusions, prior authorization, fee schedule).
2. Reviews medical consistency between procedures and diagnoses, using the AI model only for borderline cases.
3. Prices each line: allowed amount, deductible, copay, plan paid and patient responsibility.
4. Decides the outcome: **pay**, **pend** or **reject**.
5. When the outcome is **pend**, pauses the claim until a reviewer resumes it with pay or reject.

## Clarifications

### Session 2026-12-17

- Q: Which pricing formula applies, given the example claim's amounts do not add up? → A: The plan formula. allowed = min(billed, fee schedule rate × quantity); deductible = min(amount after earlier lines, deductible remaining), carried across lines in line order; copay = (allowed − deductible) × copay percentage; plan paid = allowed − deductible − copay; patient responsibility = deductible + copay. The contractual write-off (billed − allowed, CO-45) is never billed to the patient. The example claim is used with corrected amounts as test data.
- Q: What sends a claim to review, and how are out-of-network providers priced? → A: Pend when the total billed amount is over 50,000, when prior authorization is required, or when the medical review is inconsistent or its confidence is below 0.8. Out-of-network lines are priced at the in-network fee schedule rate, then the plan pays the policy's out-of-network coverage percentage of what it would otherwise pay; the patient pays the rest of the allowed amount. There is no balance billing above the allowed amount. A claim with some lines denied and at least one payable line is **pay**.
- Q: Which features are in this round? → A: Features 003 (adjudication) and 004 (settlement and remittance). Appeals follow later as feature 006 (renumbered on 2026-12-18 when feature 005 became agent orchestration).
- Q: How do paused claims survive between program runs? → A: A LangGraph checkpointer stored in a local SQLite file (`langgraph-checkpoint-sqlite`, an approved addition to the LangGraph family). Tests use the in-memory checkpointer.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Price and decide clean claims automatically (Priority: P1)

A claims processor runs adjudication on the claims folder. Each valid claim is checked against the rules, priced line by line and given a final outcome of pay or reject without any manual step.

**Why this priority**: Automatic pricing and decisions are the core value of adjudication. Most claims should never need a person.

**Independent Test**: Seed the adjudication tables with synthetic rows, give the Adjudication Agent prepared claim records (no claim files, no AI model) and check each line's amounts, reason codes and the claim outcome.

**Acceptance Scenarios**:

1. **Given** a valid in-network claim whose lines all pass the rules, **When** it is adjudicated, **Then** the outcome is **pay**, every line has allowed amount, deductible, copay, plan paid and patient responsibility filled in, and the claim totals equal the sums of the lines.
2. **Given** a line billed above its fee schedule rate, **When** it is priced, **Then** the allowed amount is the fee schedule rate × quantity, the line carries reason code CO-45, and the difference is not added to the patient responsibility.
3. **Given** a policy with 1,500 deductible remaining and two lines allowed at 1,100 and 950, **When** the claim is priced, **Then** line 1 applies 1,100 of deductible, line 2 applies the remaining 400, and copay is charged only on the amount left after the deductible.
4. **Given** a claim where one line is excluded by the plan and another is covered, **When** it is adjudicated, **Then** the excluded line has plan paid 0 and the exclusion reason code, the covered line is paid, and the outcome is **pay**.
5. **Given** a claim where every line is denied (for example every diagnosis code is unknown), **When** it is adjudicated, **Then** the outcome is **reject**, plan paid is 0 and each line lists its reason code.
6. **Given** a claim already finally adjudicated in an earlier run, **When** adjudication runs again, **Then** the claim is skipped and reported as already adjudicated, and the deductible is not applied twice.

---

### User Story 2 - Pend claims that need a person and resume them (Priority: P1)

Claims that need human judgment pause instead of being decided. A reviewer lists the pending claims and resumes each one with pay or reject and a note; the claim then finishes from where it stopped.

**Why this priority**: Without a safe pause, borderline claims would be paid or rejected wrongly. The pause is what makes the automatic path trustworthy.

**Independent Test**: With the in-memory checkpointer, adjudicate a claim that requires prior authorization, check it stops as pend, resume it once with pay and once with reject, and check the final records.

**Acceptance Scenarios**:

1. **Given** a line whose service requires prior authorization, **When** the claim is adjudicated, **Then** the outcome is **pend**, the pend reason names the rule, and an open review task is recorded.
2. **Given** a claim whose total billed amount is over 50,000, **When** it is adjudicated, **Then** it is pended with the reason "amount over review limit".
3. **Given** a pended claim, **When** the reviewer lists pending claims, **Then** the claim appears with its claim ID, pend reasons and proposed plan paid amount.
4. **Given** a pended claim, **When** the reviewer resumes it with **pay** and a note, **Then** the claim is priced with the current deductible, the outcome becomes **pay**, `decided_by` is `reviewer`, the note is recorded and the review task is closed.
5. **Given** a pended claim, **When** the reviewer resumes it with **reject**, **Then** the outcome becomes **reject**, plan paid is 0 and each line carries the reason code of the rule that caused the pend.
6. **Given** a claim ID that is not pending, **When** a reviewer tries to resume it, **Then** the command stops with a clear error and changes nothing.

---

### User Story 3 - Medical review for borderline diagnosis and procedure pairs (Priority: P2)

When a line's procedure does not match its diagnoses in the rules table, the agent asks the AI model whether the pair is medically consistent. A consistent answer with high confidence lets the claim continue; anything else pends it for a person.

**Why this priority**: It reduces manual reviews, but the automatic path and the pause work without it.

**Independent Test**: Use a fake medical reviewer that returns consistent, inconsistent and unsure answers, and check the claim continues or pends accordingly; check that no model call happens for lines with no borderline result.

**Acceptance Scenarios**:

1. **Given** a line whose diagnoses match the procedure's rules, **When** the claim is adjudicated, **Then** no AI model call is made and the medical review method is `rules`.
2. **Given** a borderline line and a model answer "consistent" with confidence 0.9, **When** the claim is adjudicated, **Then** the line continues to pricing and the medical review method is `groq`.
3. **Given** a borderline line and a model answer "inconsistent" or confidence below 0.8, **When** the claim is adjudicated, **Then** the claim is pended with the model's concerns as the pend reason.
4. **Given** a borderline line and no AI model configured, **When** the claim is adjudicated, **Then** the claim is pended with the reason "medical review needs a person" and no error is raised.
5. **Given** any model call, **When** the request is built, **Then** it contains only diagnosis and procedure codes and descriptions, never the patient's name, ID or date of birth.

---

### User Story 4 - Run adjudication end to end and see the result (Priority: P2)

The user runs one command on the claims folder. It reads and validates the claims (features 001 and 002), adjudicates the valid ones and prints and saves the result.

**Why this priority**: It ties the stages together, but each part can be used and tested without it.

**Independent Test**: Run the command on a temporary folder of synthetic JSON claims with temporary reference and claims databases and check the console, the saved report and the exit code.

**Acceptance Scenarios**:

1. **Given** the claims folder, **When** the user runs the adjudication command, **Then** the console shows the validation summary, then `Total claims`, `Pay`, `Pend`, `Reject`, `Skipped`, the plan paid total per currency and `Groq API used: no` or `yes (<n> of <total> claims)`, and the path of the saved adjudication report.
2. **Given** invalid claims from validation, **When** adjudication runs, **Then** they are not adjudicated and are counted as skipped with the reason "failed validation".
3. **Given** a missing claims folder or reference database, **When** the user runs the command, **Then** it stops with the same errors and exit codes as feature 002.

---

### Edge Cases

- **Missing fee schedule rate** for a line's service code: the claim is pended with the reason "no fee schedule rate"; no price is invented.
- **Missing benefit row** for the plan and service category: the claim is pended with the reason "no benefit rule for plan".
- **Out-of-network provider whose plan has 0% out-of-network coverage**: the line is denied with the not-covered reason code.
- **Line with no diagnosis pointers**: diagnosis checks use all the claim's diagnoses.
- **Deductible already used up by earlier claims in the same plan year**: no deductible is applied.
- **Policy, deductible and copay values** come from the reference `policyDetails` row (already confirmed to match the claim by feature 002), not from the claim file.
- **Currency of the fee schedule differs from the claim currency**: the line is pended with the reason "no fee schedule rate" (no currency conversion).
- **Reviewer resumes a claim twice**: the second resume is refused because the claim is no longer pending.
- **Adjudication database missing**: it is created on first run.
- **AI model call fails**: the claim is pended; the call still counts as Groq used (as in feature 002).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The Adjudication Agent MUST take only claims whose feature 002 report status is `valid`. Other claims MUST be counted as skipped with the reason "failed validation".
- **FR-002**: The agent MUST check every line against these rules, each identified by a rule ID: diagnosis code known and billable (`DX_VALID`), procedure and diagnosis consistent (`DX_PROCEDURE_MATCH`), service not excluded by the plan (`EXCLUDED`), service covered by the plan (`COVERED`), benefit rule present (`BENEFIT_FOUND`), prior authorization not required (`PRIOR_AUTH`), fee schedule rate present (`FEE_FOUND`), out-of-network coverage available (`OON_COVERED`), and at claim level the review amount limit (`AMOUNT_LIMIT`) and a recognized settlement mode (`SETTLEMENT_MODE`, used by feature 004).
- **FR-003**: The effect of each failed rule MUST come from a `decisionRules` reference table: `deny_line` (the line is denied with the rule's reason code), `pend` (the claim goes to review) or `reject_claim` (the claim is rejected). Changing a rule's effect MUST be a data change, not a code change.
- **FR-004**: The agent MUST price each line that is not denied using the formula in Clarifications, in line-number order, with the deductible carried across lines and across earlier finally paid claims of the same policy and plan year. All amounts MUST be rounded to 2 decimal places, half up. Denied lines MUST have allowed amount, deductible, copay and plan paid of 0 and patient responsibility of 0.
- **FR-005**: The agent MUST fill each line's `adjudication` block (allowed amount, deductible applied, copay applied, plan paid, patient responsibility, adjustment reason codes) and the claim `totals` (total allowed, total plan paid, total patient responsibility) for every outcome.
- **FR-006**: The outcome MUST be decided by code, never by the AI model: **reject** when any `reject_claim` rule failed or every line is denied; otherwise **pend** when any `pend` rule failed; otherwise **pay**. The claim `status` MUST be set to `approved` for pay, `pended` for pend and `denied` for reject.
- **FR-007**: Each claim MUST record an adjudication result with the outcome, who decided (`auto` or `reviewer`), when, the reasons, the pend reasons, and a rule trace listing each rule checked, the line it applied to, the result and any reason code.
- **FR-008**: For each borderline `DX_PROCEDURE_MATCH` result the agent MUST ask the medical reviewer (the AI model) for `consistent`, `concerns` and `confidence`. Only a consistent answer with confidence of at least 0.8 clears the rule; otherwise the claim is pended. With no model configured or a failed call, the claim MUST be pended. The model MUST NOT receive patient identifiers and MUST NOT make the claim pay or reject.
- **FR-009**: A pended claim MUST pause using a LangGraph interrupt, with its state saved by a checkpointer in a local SQLite file, keyed by claim ID. An open review task MUST be recorded with the pend reasons and the proposed plan paid amount.
- **FR-010**: A reviewer MUST be able to list pending claims and resume one with `pay` or `reject` and a note. On pay the claim MUST be priced again with the current deductible, and a line that has no fee schedule rate is priced with its billed amount as the allowed amount (the reviewer has accepted the charge); on reject every line MUST be denied with the reason code of the rule that caused the pend. The review task MUST be closed and the decision recorded with `decided_by: reviewer`.
- **FR-011**: Final outcomes (pay and reject) MUST be stored in a local adjudication database (`claims.db`), separate from the read-only reference database. On final pay, the deductible applied MUST be added to the policy's accumulator for the plan year. A claim with a final outcome MUST NOT be adjudicated again.
- **FR-012**: The new reference tables (`diagnosisCodes`, `procedureCodes`, `diagnosisProcedureRules`, `feeSchedule`, `policyBenefits`, `exclusions`, `adjustmentReasonCodes`, `decisionRules`) MUST be read-only to the agent and seeded with synthetic data only.
- **FR-013**: One command MUST run validation and adjudication end to end, print a summary (validation summary, then `Total claims`, `Pay`, `Pend`, `Reject`, `Skipped`, plan paid per currency, the Groq usage line and the saved report path) and save an adjudication report as JSON in the reports folder without overwriting earlier reports.
- **FR-014**: The agent MUST NOT write claim or member details to logs; the API key MUST never be printed. The saved report and the adjudication database are the intended outputs.
- **FR-015**: Each part (rules, pricing, decision, medical review, pause and resume, command) MUST have basic automated tests covering the main success path and at least one failure case, with no live AI model call and no dependence on real databases.

### Key Entities

- **Line Adjudication**: the existing `adjudication` block on each line: allowed amount, deductible applied, copay applied, plan paid, patient responsibility, adjustment reason codes.
- **Adjudication Result**: per claim: outcome (`pay`, `pend`, `reject`), decided by, decided at, reasons, pend reasons, rule trace, medical review (method, consistent, concerns, confidence), reviewer note.
- **Rule Check**: one rule trace entry: rule ID, line number (or none for claim-level rules), result (`pass`, `fail`, `borderline`), effect, reason code, detail.
- **Review Task**: claim ID, pend reasons, proposed plan paid, status (`open`, `resolved`), reviewer, note.
- **Accumulator**: policy number, plan year, deductible used.
- **Adjudication Report**: run totals (claims, pay, pend, reject, skipped), plan paid per currency, Groq usage, and one entry per claim with its adjudication result and line amounts.
- **Reference tables**: see FR-012; column layouts are defined in the plan's data model.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a test set of synthetic claims covering every rule, 100% of claims get the expected outcome and 100% of lines get the expected amounts to the cent.
- **SC-002**: For every priced line, patient responsibility = allowed amount − plan paid, within 0.01; for in-network lines this equals deductible + copay, so allowed = deductible + copay + plan paid.
- **SC-003**: 100% of pended claims can be resumed with pay or reject, and the resumed result matches a claim decided automatically under the same rules.
- **SC-004**: No claim is ever paid or rejected by the AI model alone: in tests with a fake model that always answers "consistent, confidence 1.0", outcomes depend only on the rules.
- **SC-005**: Running adjudication twice on the same folder never applies a deductible twice and never re-decides a final claim.
- **SC-006**: A folder of 10 claims is adjudicated in under 1 minute when no model call is needed.
- **SC-007**: All automated tests pass without network access.

## Assumptions

- Claim and line amounts are in one currency per claim; no currency conversion.
- The plan year is the calendar year of the service start date.
- Reason codes follow the common claim adjustment code style (CO-45, PR-1, PR-2 and so on) for readability. They are illustrative and have not been checked against an official code set; this is not a compliance claim.
- Rules, fee schedules and benefits are synthetic demo data, not real plan terms. This design has not been reviewed by clinical, financial or legal professionals and is not a substitute for that review.
- One reviewer acts on a claim at a time; there is no concurrent editing of review tasks.
- The command runs on the user's machine, as in features 001 and 002 (CLI only, no web interface).
