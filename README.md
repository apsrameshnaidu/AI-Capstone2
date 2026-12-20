# AI-Capstone2
Second batch of Capstone project

# Install spec-kit
uv tool install specify-cli --from git+https://github.com/github/spec-kit.git@vX.Y.Z

# Initialize the project
specify init <PROJECT_NAME> --integration claude

# Install requirements
pip install -r .\requirements.txt

# Required changes
- create .env file and provide model, groq-api-key and input-folder
- Create a folder "claims_intake" inside Documents(System folder) and update its location as an input-folder in .env file
- Drop all your claim files inside claims_intake folder

Example:
- model=<model_name>
- groq-api-key=<groq_api_key>
- input-folder='C:\Users\<username>\Documents\claims_intake'


## Speck-kit slash commands
# These commands should be run in given sequence. Start from the file where changes happened.
- /speckit-constitution
- /speckit-specify
- /speckit-plan
- /speckit-checklist
- /speckit-task
- /speckit-implement

# Run the applicatin
- uv run python -m claims.adjudicate_cli
- uv run python -m claims.adjudicate_cli pending


# To start from a clean state, delete these three files
- data/claims.db
- data/checkpoints.db
- remittances/ (the folder)


# Decide for Pending claims
To pay:

uv run python -m claims.adjudicate_cli resume CLM-2026-88503 --decision pay --note "prior auth PA-1234 on file" --reviewer "your name"

To reject:

uv run python -m claims.adjudicate_cli resume CLM-2026-88503 --decision reject --note "no prior authorization" --reviewer "your name"

# decide several claims at once (PowerShell)
$approve = "CLM-2026-88555", "CLM-2026-89205", "CLM-2026-89387"
foreach ($id in $approve) {
  uv run python -m claims.adjudicate_cli resume $id --decision pay --note "prior auth verified" --reviewer "your name"
}

# Run this comman periodically to learn whether a newer spec-kit release is available
specify self check

# Identy bug and fix a bug
specify extension add bug

In agent chat, use the same slug for each step:

/speckit-bug-assess "symptom" slug=login
/speckit-bug-fix slug=login
/speckit-bug-test slug=login



# Claim intake

The Intake Agent reads Markdown claim files and converts them to validated JSON records, and the Output Agent prints them with a summary. Both are steps of the agent pipeline described in "Agent orchestration" below.

## Install

```bash
uv sync
```

## Configure

Add these keys to `.env` in the repository root (never commit this file):

```text
model=<model name, for example openai/gpt-oss-120b>
groq-api-key=<your Groq API key>
input-folder='<optional: default claims folder, for example C:\path\to\claims_intake>'
```

The model is served by Groq, so it must be a model Groq offers. A `base-url` line is no longer used and is ignored.

The `.env` file is read from the repository root, so the command works from any directory. If there is no `.env` there, a `.env` in the current directory is used. Any setting missing from `.env` can instead come from the environment variables `CLAIMS_MODEL` and `GROQ_API_KEY`.

## Run

```bash
uv run python -m claims.cli                       # reads input-folder from .env, else documents/claims_intake
uv run python -m claims.cli path/to/other/folder  # any other folder
```

Exit codes: 0 run completed, 1 folder not found, 2 missing setting in `.env`.

## Output

Each claim prints in the nested claim schema (claim, `patient` with `policy`, `provider` with `address`, `diagnoses`, `line_items`, `totals`), with an `intake` block first that holds the source file, `valid` or `invalid`, and the list of problems. Claim `status`, each line's `adjudication` and the totals other than `total_billed` are `null` until the claim adjudication and payment agents exist. The rules each field is checked against are in the [Field Validation Rules table](specs/001-claim-intake/spec.md#field-validation-rules).

## Reference validation

Feature 002 checks each claim's patient, provider and policy details against the SQLite tables `patientDetails`, `providerDetails` and `policyDetails`, then saves a JSON report.

Optional `.env` keys: `reference-db` (default `data/reference.db`) and `reports-folder` (default `reports`). The environment variables `CLAIMS_REFERENCE_DB` and `CLAIMS_REPORTS_FOLDER` work too.

```bash
uv run python -m claims.seed_reference            # create the synthetic demo database (--force to overwrite)
uv run python -m claims.validate_cli [folder]     # validate a claims folder and save the report
```

Exit codes: 0 report saved, 1 folder not found, 3 reference database problem (no report written). Code 2 is no longer used: if `model` or `groq-api-key` is missing, a note is printed and the run continues.

Claim files that already hold the claim as JSON (on their own or in one fenced code block) are read directly with no Groq call. Groq is used only for free-text claim files, so `model` and `groq-api-key` are optional when all your claims are JSON; without them, free-text files are marked invalid.

Console summary:

```text
Total claims: 2
Valid claims: 1
Invalid claims: 1
Fields: 128 valid, 3 invalid
Groq API used: no
Invalid claim details:
  claim2.md: patient.patient_id (missing), patient (identifier missing), policy (identifier missing)
Report saved: reports\validation-report-20261217-101500.json
```

The saved report also records `groq_api_used`, `groq_calls` and, for each claim, `read_method` (`json`, `groq`, or `null` when the file could not be read).

The report file holds claim and reference values. Here they are synthetic only, and `data/*.db` and `reports/` are git-ignored. Free-text claim files are sent to Groq, so run on those only when you know they are synthetic. JSON claim files never leave your machine.

## Adjudication and payment

Features 003 and 004 take each valid claim, check it against rule tables, price each line, and decide **pay**, **pend** or **reject**. Paid claims get a payment instruction, and every final claim gets a remittance advice file. Pended claims wait for a reviewer.

The seed script now also creates the adjudication reference tables (diagnosis and procedure codes, fee schedule, plan benefits, exclusions, reason codes and the `decisionRules` table). Recreate the demo database once after upgrading:

```bash
uv run python -m claims.seed_reference --force     # adds the adjudication tables (synthetic rows)
uv run python -m claims.adjudicate_cli [folder]    # validate, then adjudicate every valid claim
uv run python -m claims.adjudicate_cli pending     # list claims waiting for review
uv run python -m claims.adjudicate_cli resume CLM-2026-00003 --decision pay --note "auth on file"
uv run python -m claims.adjudicate_cli resume CLM-2026-00004 --decision pay --payee member
```

`--payee provider|member` is needed only when a claim was pended because its settlement mode is unknown.

**100-claim sample dataset.** `assets/claims.json` holds 100 synthetic claims. The seed script loads reference rows for them, so that 80 pass validation and 20 fail on purpose; the reasons are listed in `src/claims/sample_reference_data.py` (`INVALID_CLAIMS`). The intake reads one claim per file, so to run the dataset, split it into one `.md` file per claim in a folder and pass that folder:

```bash
uv run python -c "import json, pathlib; d = pathlib.Path('sample_claims'); d.mkdir(exist_ok=True); [(d / f\"{c['claim_id']}.md\").write_text(json.dumps(c, indent=2)) for c in json.load(open('assets/claims.json'))]"
uv run python -m claims.adjudicate_cli sample_claims
```

Expected: 100 claims, 80 valid and 20 invalid; of the 80, 57 pay, 21 pend (prior authorization or amount over 50,000) and 2 reject (out-of-network on a plan with no out-of-network cover).

Optional `.env` keys: `claims-db` (default `data/claims.db`), `checkpoint-db` (default `data/checkpoints.db`) and `remittances-folder` (default `remittances`). The environment variables `CLAIMS_CLAIMS_DB`, `CLAIMS_CHECKPOINT_DB` and `CLAIMS_REMITTANCES_FOLDER` work too.

How a claim is decided:

- Each line is checked in order: diagnosis valid, not excluded, benefit found, covered, out-of-network coverage, prior authorization, fee schedule rate, and diagnosis supports the procedure. The claim is also checked for billed total over 50,000 and an unknown settlement mode. What a failed rule does (deny the line, pend or reject) comes from the `decisionRules` table.
- Pricing: allowed = min(billed, fee rate x quantity); the deductible is applied line by line; copay = copay % of what is left; out-of-network lines pay the plan's out-of-network share. Amounts use decimal arithmetic rounded half up.
- Reject when every line is denied, pend when any pend rule fails, otherwise pay.
- When a diagnosis and procedure pair is not covered by the consistency rules, the Groq model is asked whether it is clinically consistent. It sees only the codes and their descriptions, never patient details. Only a consistent answer with confidence 0.8 or more clears the line. Otherwise, or with no model configured, the claim pends for a person. The model never decides pay or reject and never computes amounts.
- A reviewer's pay prices the claim again with the current deductible. A reviewer's reject denies every line.

Output: the run prints an `Adjudication:` summary after the validation summary (pay, pend, reject, skipped, plan paid per currency, Groq usage, payments) and saves `reports/adjudication-report-<time>.json`. Each final claim gets `remittances/remittance-<claim_id>.json`. Already-final and already-pending claims are skipped on the next run.

Exit codes: 0 success, 1 folder not found, 3 reference database problem (for missing adjudication tables, run the seed command with `--force`), 4 resume refused (claim not pending, or `--payee` missing when required).

Notes:

- All reference rows, rule thresholds and reason code descriptions are synthetic demo values, not a real fee schedule or official code list. The results are not a substitute for review by a qualified claims or clinical professional.
- Payment records are instructions only. Nothing connects to a payment system.
- The remittance file is a simplified JSON summary, not an X12 835 or any other standard format.
- `data/claims.db`, `data/checkpoints.db`, `reports/` and `remittances/` hold claim data and are git-ignored.

## Agent orchestration

All six agents are steps of one LangGraph pipeline (`src/claims/pipeline_graph.py`) and share one state, `PipelineState`. Each step reads what earlier steps wrote and adds its own result.

```
START -> intake -> stop "intake":  output -> END                        (claims.cli)
                -> validate -> report -> stop "validate": END            (claims.validate_cli)
                                      -> select -> adjudicate_claims -> adjudication_report -> END
                                                                         (claims.adjudicate_cli)
```

- `select` skips claims that failed validation, are already final or are already pending.
- `adjudicate_claims` runs the per-claim adjudication graph (`adjudication_graph.py`) for each selected claim with thread ID = claim ID, so a pended claim pauses on its own and `resume` continues just that claim.
- The CLIs only build the pipeline, set the stop point and run it. Design notes: `specs/005-agent-orchestration`.

## Test and lint

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Tests use a fake extractor and a fake medical reviewer and need no API key or network. All claim files in this repository are synthetic.


## Important Notes
- For intake claim agent, Groq LLM call will only happen if data is in messy free-text format



