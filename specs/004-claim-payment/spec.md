# Feature Specification: Claim Payment (Settlement and Remittance)

**Feature Branch**: `004-claim-payment`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: same request as feature 003 ("... payment determination, settlement, remittance and appeals. After completing these steps the final output should be pay, pend or reject."). This feature covers settlement and remittance. Design reference: `docs/claim-adjudication-plan.docx`.

**Depends on**: feature 003 (`specs/003-claim-adjudication`), which decides pay, pend or reject and prices every line.

## Overview

Claim payment is the third stage of the claims pipeline (constitution principle II). After the Adjudication Agent reaches a final outcome, the **Payment Agent**:

1. **Settles** a paid claim: decides who is paid (the provider for cashless policies, the member for reimbursement policies) and records a payment instruction for the total plan paid amount.
2. **Writes a remittance advice** for every final claim (pay or reject): a JSON file that explains, line by line, what was billed, allowed, applied to the deductible and copay, paid by the plan and owed by the patient, with the reason codes and their descriptions.

Payment records are instructions only. The application never connects to a bank or payment system (constitution, Additional Constraints).

## Clarifications

### Session 2026-12-17

- Q: Who is paid? → A: The provider when the policy's settlement mode is `cashless`; the member (patient) when it is `reimbursement`. Any other or missing mode pends the claim during adjudication (rule `SETTLEMENT_MODE`), because the payee cannot be decided. A reviewer who resumes such a claim with pay must name the payee (`provider` or `member`).
- Q: What happens to a paid claim whose plan paid total is 0 (for example everything went to the deductible)? → A: The outcome stays **pay**. A payment record is written with amount 0 and status `no_payment_due`, and the remittance advice is still produced so the patient sees what they owe.
- Q: Is the remittance a standard electronic remittance (X12 835)? → A: No. It is a simplified JSON remittance advice for this project and must not be described as an X12 835.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Settle paid claims (Priority: P1)

When a claim's final outcome is pay, the Payment Agent decides the payee and records a payment instruction.

**Why this priority**: A paid claim is not finished until someone is due the money; settlement is the outcome the provider or member cares about.

**Independent Test**: Give the Payment Agent adjudicated claims (no files, no model) with cashless and reimbursement policies and check the payment records.

**Acceptance Scenarios**:

1. **Given** a paid claim with a cashless policy and total plan paid 1,395.00 INR, **When** it is settled, **Then** one payment record is written with payee type `provider`, the provider ID, amount 1,395.00, currency INR and status `instructed`.
2. **Given** a paid claim with a reimbursement policy, **When** it is settled, **Then** the payee type is `member` and the payee ID is the patient ID.
3. **Given** a paid claim with total plan paid 0, **When** it is settled, **Then** a payment record is written with amount 0 and status `no_payment_due`.
4. **Given** a rejected claim, **When** the Payment Agent runs, **Then** no payment record is written.
5. **Given** a claim whose policy has no recognized settlement mode, **When** it is adjudicated, **Then** it is pended with the reason "settlement mode unknown" and no payment is written; **when** a reviewer resumes it with pay and payee `member`, **Then** the payment is made to the member; **when** the reviewer resumes it with pay but no payee, **Then** the resume is refused with a clear error.

---

### User Story 2 - Remittance advice for every final claim (Priority: P1)

For every claim with a final outcome, the Payment Agent writes a remittance advice file that a provider or member can read to understand the decision.

**Why this priority**: The remittance is how the decision is explained; without it a reject or partial payment cannot be understood or appealed.

**Independent Test**: Give the remittance builder an adjudicated claim and check the file's content and the reason code descriptions.

**Acceptance Scenarios**:

1. **Given** a paid claim, **When** the remittance is written, **Then** one JSON file per claim is saved in the remittances folder with the claim ID, outcome, payee, payment ID, currency, one entry per line (billed, allowed, deductible, copay, plan paid, patient responsibility, reason codes with descriptions) and claim totals.
2. **Given** a rejected claim, **When** the remittance is written, **Then** it shows plan paid 0, the reason codes for every line and no payment ID.
3. **Given** a reason code that has no description in the reference table, **When** the remittance is written, **Then** the code is shown with the description "unknown reason code".
4. **Given** a remittance already written for a claim, **When** the remittance is written again, **Then** the earlier file is not overwritten.

---

### User Story 3 - Payment results in the run output (Priority: P2)

The adjudication command's summary and report include the settlement results.

**Why this priority**: It completes the end-to-end view; the parts work without it.

**Independent Test**: Run the command on synthetic claims and check the summary lines and report fields.

**Acceptance Scenarios**:

1. **Given** a run with paid claims, **When** it finishes, **Then** the console shows `Payments: <n> instructed, <m> no payment due` and the remittances folder path.
2. **Given** a pended claim that a reviewer later resumes with pay, **When** the resume finishes, **Then** the claim is settled and its remittance written in the same step.

---

### Edge Cases

- **Remittances folder missing**: it is created.
- **Same claim settled twice** (for example by a resume after an earlier final run): refused, because a final claim is never re-adjudicated (feature 003 FR-011).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The Payment Agent MUST run only for claims with a final outcome of pay or reject from feature 003.
- **FR-002**: For a paid claim, the agent MUST decide the payee from the policy settlement mode (`cashless` → provider, `reimbursement` → member) and write one payment record: payment ID (`PAY-<claim_id>`), claim ID, payee type, payee ID, amount (the claim's total plan paid), currency, status (`instructed`, or `no_payment_due` when the amount is 0) and created time.
- **FR-003**: If the settlement mode is missing or not recognized, the claim MUST be pended during adjudication (rule `SETTLEMENT_MODE`, severity `pend`) and no payment record written. When a reviewer resumes it with pay, the reviewer MUST name the payee type (`provider` or `member`); a resume with pay and no payee MUST be refused without changing anything.
- **FR-004**: For every final claim, the agent MUST write one remittance advice JSON file in the remittances folder containing: claim ID, outcome, decided by, payee type and ID (pay only), payment ID (pay only), currency, one entry per line (line number, service code, billed, allowed, deductible applied, copay applied, plan paid, patient responsibility, reason codes each with its description from `adjustmentReasonCodes`) and the claim totals.
- **FR-005**: Remittance files MUST never overwrite an earlier file; the payment record and the remittance file path MUST be stored in the adjudication database (`payments`, `remittances` tables).
- **FR-006**: Payment records MUST be instructions only; the application MUST NOT connect to any payment system.
- **FR-007**: The run summary MUST add `Payments: <n> instructed, <m> no payment due` and the remittances folder; the adjudication report MUST include each claim's payment record and remittance file.
- **FR-008**: Settlement and remittance MUST also run when a reviewer resumes a pended claim to a final outcome.
- **FR-009**: The remittance MUST NOT be labelled as an X12 835 or any other standard format.
- **FR-010**: Each part (payee decision, payment record, remittance building, resume path) MUST have basic automated tests covering the main success path and at least one failure case, offline.

### Key Entities

- **Payment Record**: payment ID, claim ID, payee type (`provider`, `member`), payee ID, amount, currency, status (`instructed`, `no_payment_due`), created at.
- **Remittance Advice**: the JSON file described in FR-004.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of paid claims get exactly one payment record whose amount equals the claim's total plan paid to the cent.
- **SC-002**: 100% of final claims (pay and reject) get exactly one remittance file, and the sum of its line plan paid amounts equals the payment amount.
- **SC-003**: 100% of reason codes in remittances show a description (from the table or "unknown reason code").
- **SC-004**: No test or run makes a network call to a payment system.

## Assumptions

- One payment per claim; no splitting across payees and no batching of payments.
- The payee for a member is identified by the patient ID; bank details are out of scope.
- All data is synthetic. Reason code descriptions are illustrative and not checked against an official code set; this is not a compliance claim.
