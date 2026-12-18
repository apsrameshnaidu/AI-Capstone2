# Data Model: Claim Adjudication

All data is synthetic. Reason codes and descriptions are illustrative.

## Reference tables (in `reference.db`, read-only to the agent)

### diagnosisCodes

| Column | Type | Notes |
|--------|------|-------|
| `code` | TEXT PK | ICD-10 code, for example `J06.9` |
| `description` | TEXT | |
| `billable` | INTEGER | 1 billable, 0 header code (not billable) |

### procedureCodes

| Column | Type | Notes |
|--------|------|-------|
| `code_system` | TEXT | `CPT`, `HCPCS`, `OTHER` |
| `code` | TEXT | PK with `code_system` |
| `description` | TEXT | |
| `category` | TEXT | `office_visit`, `lab`, `diagnostic`, `imaging`, `surgery` |

### diagnosisProcedureRules

| Column | Type | Notes |
|--------|------|-------|
| `service_code` | TEXT | procedure code |
| `diagnosis_prefix` | TEXT | a diagnosis code that starts with this prefix supports the procedure |

A procedure with no rows here has no consistency rule (always passes).

### feeSchedule

| Column | Type | Notes |
|--------|------|-------|
| `code_system` | TEXT | |
| `code` | TEXT | |
| `currency` | TEXT | ISO 4217 |
| `allowed_amount` | REAL | rate per unit; PK (`code_system`, `code`, `currency`) |

### policyBenefits

| Column | Type | Notes |
|--------|------|-------|
| `plan_name` | TEXT | matches `policyDetails.plan_name` |
| `category` | TEXT | PK with `plan_name` |
| `covered` | INTEGER | 1 or 0 |
| `prior_auth_required` | INTEGER | 1 or 0 |
| `oon_coverage_pct` | REAL | 0 to 100; plan share for out-of-network lines |

### exclusions

| Column | Type | Notes |
|--------|------|-------|
| `plan_name` | TEXT | |
| `code_prefix` | TEXT | a service code starting with this is excluded |
| `reason` | TEXT | |

### adjustmentReasonCodes

| Column | Type | Notes |
|--------|------|-------|
| `code` | TEXT PK | for example `CO-45` |
| `description` | TEXT | |

### decisionRules

| Column | Type | Notes |
|--------|------|-------|
| `rule_id` | TEXT PK | see Rules below |
| `effect` | TEXT | `deny_line`, `pend`, `reject_claim` |
| `reason_code` | TEXT | code used when the rule denies a line, or when a reviewer rejects a claim pended by it |
| `description` | TEXT | |

### Rules (seeded `decisionRules` rows)

| rule_id | Level | Fails when | Effect | Reason code |
|---------|-------|------------|--------|-------------|
| `DX_VALID` | line | a diagnosis the line points to is unknown or not billable | deny_line | CO-16 |
| `EXCLUDED` | line | an exclusion for the plan matches the service code | deny_line | CO-96 |
| `BENEFIT_FOUND` | line | the procedure has no category, or the plan has no benefit row for it | pend | CO-16 |
| `COVERED` | line | the benefit row has `covered = 0` | deny_line | CO-204 |
| `OON_COVERED` | line | provider out of network and `oon_coverage_pct = 0` | deny_line | CO-204 |
| `PRIOR_AUTH` | line | the benefit row requires prior authorization | pend | CO-197 |
| `FEE_FOUND` | line | no fee schedule rate for the code and claim currency | pend | CO-16 |
| `DX_PROCEDURE_MATCH` | line | consistency rules exist and no diagnosis matches; the medical reviewer did not clear it | pend | CO-11 |
| `AMOUNT_LIMIT` | claim | total billed > 50,000 | pend | CO-50 |
| `SETTLEMENT_MODE` | claim | settlement mode not `cashless` or `reimbursement` (used by feature 004) | pend | CO-16 |

Line rules run in the order above; after a line is denied, its remaining rules are not checked. Pricing also always adds CO-45 when allowed < billed, PR-1 when deductible > 0 and PR-2 when copay > 0.

### Sample dataset rows (revision 2026-12-17)

`seed_reference` also loads adjudication rows for the 100-claim dataset in `assets/claims.json` (`sample_reference_data.py`). These rows add the dataset's diagnosis and procedure codes, with new categories `emergency`, `inpatient`, `minor_procedure` and `therapy`. They also add consistency rules taken from the diagnosis pointers in the data, and INR fee rates (the median allowed amount per unit in the data, or the median charge when the data has none). Finally, they add benefits for the dataset's six plans:

| Plan | Not covered | Prior authorization | Out-of-network % |
|------|-------------|---------------------|------------------|
| Comprehensive Care Plus | none | imaging, surgery | 60 |
| Corporate Group Shield | none | none | 70 |
| Essential Health Basic | minor_procedure, therapy | surgery | 0 |
| Family Floater Gold | none | surgery | 60 |
| Premier Wellness Platinum | none | none | 80 |
| Senior Secure Plan | none | surgery | 50 |

Rows the demo seed already had are kept unchanged.

## Operational tables (in `claims.db`, read-write)

### adjudications

| Column | Type | Notes |
|--------|------|-------|
| `claim_id` | TEXT PK | |
| `outcome` | TEXT | CHECK in (`pay`, `reject`) (final outcomes only) |
| `decided_by` | TEXT | `auto`, `reviewer` |
| `decided_at` | TEXT | ISO 8601 |
| `currency` | TEXT | |
| `total_allowed`, `total_plan_paid`, `total_patient_responsibility` | REAL | |
| `result_json` | TEXT | the full `AdjudicatedClaim` as JSON |

### adjudicationLines

| Column | Type | Notes |
|--------|------|-------|
| `claim_id`, `line_number` | TEXT, INTEGER | PK |
| `allowed_amount`, `deductible_applied`, `copay_applied`, `plan_paid`, `patient_responsibility` | REAL | |
| `reason_codes` | TEXT | comma-separated |

### reviewTasks

| Column | Type | Notes |
|--------|------|-------|
| `claim_id` | TEXT PK | |
| `status` | TEXT | `open`, `resolved` |
| `pend_reasons` | TEXT | JSON list |
| `proposed_plan_paid` | REAL | |
| `currency` | TEXT | |
| `opened_at`, `resolved_at` | TEXT | |
| `reviewer`, `decision`, `note` | TEXT | set on resume |

### accumulators

| Column | Type | Notes |
|--------|------|-------|
| `policy_number`, `plan_year` | TEXT, INTEGER | PK |
| `deductible_used` | REAL | |

### auditLog

| Column | Type | Notes |
|--------|------|-------|
| `id` | INTEGER PK | |
| `claim_id`, `step`, `actor`, `at`, `detail` | TEXT | IDs and outcomes only, no member details |

## Models (`adjudication_models.py`, Pydantic)

### RuleCheck

| Field | Type | Notes |
|-------|------|-------|
| `rule` | str | rule ID |
| `line` | int \| None | None for claim-level rules |
| `result` | `pass` \| `fail` | |
| `effect` | `deny_line` \| `pend` \| `reject_claim` \| None | set when `result = fail` |
| `reason_code` | str \| None | |
| `detail` | str \| None | short reason, for example "prior authorization required" |

### MedicalReview

| Field | Type | Notes |
|-------|------|-------|
| `method` | `rules` \| `groq` \| `human` | `rules` when no line was borderline; `groq` when the model was called; `human` when no model was available |
| `consistent` | bool \| None | |
| `concerns` | list[str] | |
| `confidence` | float \| None | |

### AdjudicationResult

| Field | Type | Notes |
|-------|------|-------|
| `outcome` | `pay` \| `pend` \| `reject` | |
| `decided_by` | `auto` \| `reviewer` | |
| `decided_at` | str | ISO 8601 |
| `reasons` | list[str] | |
| `pend_reasons` | list[str] | |
| `rule_trace` | list[RuleCheck] | |
| `medical_review` | MedicalReview | |
| `reviewer` | str \| None | |
| `reviewer_note` | str \| None | |
| `payment` | PaymentRecord \| None | feature 004 |
| `remittance_file` | str \| None | feature 004 |

### AdjudicatedClaim

| Field | Type | Notes |
|-------|------|-------|
| `claim` | ClaimRecord | with `status`, line `adjudication` and `totals` filled |
| `result` | AdjudicationResult | |

### PendingClaim (for `pending` listing)

`claim_id`, `pend_reasons`, `proposed_plan_paid`, `currency`, `opened_at`.

### AdjudicationReport

| Field | Type | Notes |
|-------|------|-------|
| `generated_at` | str | |
| `claims_folder` | str | |
| `totals` | object | `claims`, `pay`, `pend`, `reject`, `skipped` (int) |
| `plan_paid_by_currency` | dict[str, float] | final pay claims only |
| `groq_api_used` | bool | |
| `groq_calls` | int | claims whose medical review method is `groq` |
| `claims` | list[AdjudicatedClaim] | |
| `skipped` | list[object] | `source_file`, `claim_id`, `reason` (`failed validation`, `already adjudicated`, `already pending`) |

## Line pricing (spec Clarifications)

For each line not denied, in line order, with `remaining` = starting deductible:

```text
allowed    = min(billed, rate × quantity)      (reviewer pay with no rate: allowed = billed)
deductible = min(allowed, remaining); remaining -= deductible
copay      = (allowed − deductible) × copay_pct / 100
plan_paid  = allowed − deductible − copay                          (in network)
plan_paid  = (allowed − deductible − copay) × oon_pct / 100        (out of network)
patient    = allowed − plan_paid
```

`billed` is `total_charge`; `quantity` defaults to 1. Every step rounds to 0.01 half up.
