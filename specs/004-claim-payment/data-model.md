# Data Model: Claim Payment

## PaymentRecord (`adjudication_models.py`)

| Field | Type | Notes |
|-------|------|-------|
| `payment_id` | str | `PAY-<claim_id>` |
| `claim_id` | str | |
| `payee_type` | `provider` \| `member` | from settlement mode, or the reviewer's `--payee` |
| `payee_id` | str \| None | provider ID (or NPI/registration ID) for provider; patient ID for member |
| `amount` | float | the claim's `totals.total_plan_paid` |
| `currency` | str | |
| `status` | `instructed` \| `no_payment_due` | `no_payment_due` when amount is 0 |
| `created_at` | str | ISO 8601 |

## Remittance advice (JSON file `remittances/remittance-<claim_id>.json`)

```json
{
  "document": "remittance advice (simplified, not X12 835)",
  "claim_id": "CLM-2026-00001",
  "outcome": "pay",
  "decided_by": "auto",
  "payee_type": "member",
  "payee_id": "PAT-10492",
  "payment_id": "PAY-CLM-2026-00001",
  "currency": "INR",
  "lines": [
    {
      "line_number": 2,
      "service_code": "87880",
      "billed": 950.0,
      "allowed": 950.0,
      "deductible_applied": 400.0,
      "copay_applied": 55.0,
      "plan_paid": 495.0,
      "patient_responsibility": 455.0,
      "reason_codes": [
        {"code": "PR-1", "description": "Deductible amount"},
        {"code": "PR-2", "description": "Coinsurance amount"}
      ]
    }
  ],
  "totals": {"total_billed": 2150.0, "total_allowed": 2050.0, "total_plan_paid": 495.0, "total_patient_responsibility": 1555.0}
}
```

For a reject, `payee_type`, `payee_id` and `payment_id` are null and plan paid is 0. A name clash adds `-1`, `-2` to the file name.

## Tables (`claims.db`)

### payments

`payment_id` TEXT PK, `claim_id` TEXT UNIQUE, `payee_type`, `payee_id`, `amount` REAL, `currency`, `status`, `created_at`.

### remittances

`claim_id` TEXT PK, `payment_id` TEXT NULL, `file_path` TEXT, `created_at` TEXT.
