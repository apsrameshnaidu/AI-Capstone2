# Data Model: Claim Intake Agents

All models are Pydantic models in `src/claims/models.py`.

## ClaimExtraction

What the LLM returns for one Markdown file. Every field is optional because the document may be incomplete; validation decides what is missing.

| Field | Type | Notes |
|-------|------|-------|
| claim_id | str or None | |
| member_id | str or None | |
| member_name | str or None | |
| member_dob | str or None | As written in the file; normalized later |
| provider_name | str or None | |
| provider_npi | str or None | |
| date_of_service | str or None | As written in the file; normalized later |
| diagnosis_codes | list[str] | Empty list if none |
| procedure_codes | list[str] | Empty list if none |
| billed_amount | str or None | As written (for example "$1,250.00"); parsed later |

## ClaimRecord

One validated claim, produced by the Intake Agent.

| Field | Type | Notes |
|-------|------|-------|
| source_file | str | File name only, for example `claim_001.md` |
| claim_id | str or None | |
| member_id | str or None | |
| member_name | str or None | |
| member_dob | str or None | `YYYY-MM-DD` when valid |
| provider_name | str or None | |
| provider_npi | str or None | |
| date_of_service | str or None | `YYYY-MM-DD` when valid |
| diagnosis_codes | list[str] | |
| procedure_codes | list[str] | |
| billed_amount | float or None | US dollars |
| status | "valid" or "invalid" | |
| problems | list[str] | Empty when valid; each names the field, for example `member_id: missing` |

**Validation rules**

- Required: `claim_id`, `member_id`, `provider_npi`, `date_of_service`, at least one `procedure_codes` entry, `billed_amount`.
- `date_of_service`, `member_dob`: must parse as a real date; stored as `YYYY-MM-DD`.
- `billed_amount`: strip `$` and `,`, must be a number >= 0.
- `provider_npi`: exactly 10 digits.
- `status` is `valid` only when `problems` is empty.
- If the file is empty, unreadable or the extractor fails, the record has only `source_file`, `status = invalid` and one problem describing the reason.

## IntakeResponse

What the Intake Agent hands to the Output Agent.

| Field | Type | Notes |
|-------|------|-------|
| folder | str | Folder that was read |
| claims | list[ClaimRecord] | One per `.md` file, sorted by file name |
| files_read | int | Number of `.md` files found |
| valid_count | int | |
| invalid_count | int | |

## Graph State (LangGraph)

`IntakeState` (TypedDict) in `src/claims/graph.py`:

| Key | Type | Set by |
|-----|------|--------|
| folder | str | CLI (input) |
| intake_response | IntakeResponse | `intake` node |
| printed | str | `output` node (the text that was printed) |
