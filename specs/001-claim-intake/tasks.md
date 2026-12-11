---

description: "Task list for the Claim Intake Agents feature"
---

# Tasks: Claim Intake Agents

**Input**: Design documents from `/specs/001-claim-intake/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, contracts/agents.md, quickstart.md

**Tests**: Required. Spec FR-011 and Constitution Principle III require basic tests for every agent (success path plus at least one failure case) with no live LLM calls.

**Organization**: Tasks are grouped by user story so each story can be implemented and tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2)
- Paths are relative to the repository root (single project, `src/` layout)

## Decisions used by these tasks (open items in checklists/input-folder.md)

- Default input folder is `documents/claims_intake`, resolved against the current working directory (run commands from the repository root).
- If the folder (default or user-supplied) does not exist, the CLI prints `Error: folder not found: <path>` and exits with code 1. It does not create the folder.
- `documents/claims_intake/` is committed to git and holds only synthetic sample claims.
- `.md` matching is case-insensitive; files starting with `.` or `~` are skipped; files are read as UTF-8.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and tooling

- [X] T001 Create `pyproject.toml` at repository root: project name `claims`, `requires-python = ">=3.11"`, `src/` layout package `claims`, dependencies `langchain`, `langchain-openai`, `langgraph`, `python-dotenv`; dev dependency group with `pytest` and `ruff`; `[tool.pytest.ini_options]` with `testpaths = ["tests"]` and `pythonpath = ["src"]`; `[tool.ruff]` with `line-length = 100`, `target-version = "py311"` and `[tool.ruff.lint] select = ["E", "F", "I", "UP", "B"]`
- [X] T002 Create package folders and empty init files: `src/claims/__init__.py`, `src/claims/agents/__init__.py`, `tests/__init__.py`, `tests/fixtures/` (each init file has a one-line module docstring)
- [X] T003 [P] Create or update `.gitignore` at repository root with `.env`, `.env.*`, `__pycache__/`, `*.pyc`, `.venv/`, `venv/`, `dist/`, `*.egg-info/`, `.pytest_cache/`, `.ruff_cache/`, `.DS_Store`, `Thumbs.db`
- [X] T004 Run `uv sync` and confirm `uv run python -c "import langchain, langgraph, dotenv"` succeeds

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Data models, configuration and validation that both stories depend on

**CRITICAL**: No user story work can begin until this phase is complete

- [X] T005 [P] Create Pydantic models in `src/claims/models.py` per data-model.md: `ClaimExtraction` (all fields optional: `claim_id`, `member_id`, `member_name`, `member_dob`, `provider_name`, `provider_npi`, `date_of_service`, `billed_amount` as `str | None`; `diagnosis_codes` and `procedure_codes` as `list[str]` defaulting to empty list; add a `Field(description=...)` to each field to guide the LLM); `ClaimRecord` (`source_file: str`, the same claim fields with `member_dob` and `date_of_service` as `YYYY-MM-DD` strings or None, `billed_amount: float | None`, `status: Literal["valid", "invalid"]`, `problems: list[str]`); `IntakeResponse` (`folder: str`, `claims: list[ClaimRecord]`, `files_read: int`, `valid_count: int`, `invalid_count: int`)
- [X] T006 [P] Create `src/claims/config.py` with `load_settings(env_path: Path = Path(".env")) -> Settings` that reads the file with `dotenv_values()` and returns a dataclass `Settings(model: str, api_key: str, base_url: str | None)` from keys `model`, `api-key` and optional `base-url`; raise `ConfigError(f"missing '{key}' in .env")` naming only the key, never the value, when a key is missing or empty
- [X] T007 [P] Write tests in `tests/test_validation.py` for `validate_extraction`: a complete extraction returns `status == "valid"` and empty `problems`; missing `member_id` gives problem `member_id: missing`; no procedure codes gives `procedure_codes: missing`; `billed_amount "$1,250.00"` becomes `1250.0`; `billed_amount "abc"` and `"-5"` are invalid; `date_of_service "02/30/2026"` is invalid; `"03/15/2026"` and `"2026-03-15"` both become `"2026-03-15"`; `provider_npi "12345"` is invalid
- [X] T008 Implement `validate_extraction(extraction: ClaimExtraction, source_file: str) -> ClaimRecord` in `src/claims/validation.py` so T007 passes. Rules quoted from data-model.md: "Required: `claim_id`, `member_id`, `provider_npi`, `date_of_service`, at least one `procedure_codes` entry, `billed_amount`." "`date_of_service`, `member_dob`: must parse as a real date; stored as `YYYY-MM-DD`." (accept `YYYY-MM-DD`, `MM/DD/YYYY` and `Month D, YYYY`) "`billed_amount`: strip `$` and `,`, must be a number >= 0." "`provider_npi`: exactly 10 digits." "`status` is `valid` only when `problems` is empty." Each problem string has the form `<field>: <reason>`. Also add `invalid_record(source_file: str, reason: str) -> ClaimRecord` for files that could not be read or extracted
- [X] T009 [P] Write tests in `tests/test_config.py`: a temp `.env` with `model` and `api-key` returns `Settings` with `base_url is None`; adding `base-url` sets `base_url`; a temp `.env` missing `api-key` raises `ConfigError` whose message contains `api-key` and does not contain the model value

**Checkpoint**: `uv run pytest tests/test_validation.py tests/test_config.py` passes

---

## Phase 3: User Story 1 - Convert claim documents to JSON (Priority: P1) MVP

**Goal**: The Intake Agent reads every `.md` file in a folder and returns an `IntakeResponse` with one validated `ClaimRecord` per file.

**Independent Test**: Call `run_intake(folder, fake_extract)` on `tests/fixtures/` copies in a temp folder and check record count, field values, status and problems, with no LLM.

### Tests for User Story 1

- [X] T010 [P] [US1] Create synthetic test fixtures: `tests/fixtures/claim_complete.md` (all fields as labeled lines), `tests/fixtures/claim_missing_member.md` (no member ID), `tests/fixtures/claim_empty.md` (empty file), `tests/fixtures/notes.txt` (must be ignored)
- [X] T011 [US1] Write tests in `tests/test_intake_agent.py` using a fake extractor (a function that returns a fixed `ClaimExtraction` keyed by text content, and one that raises `RuntimeError`): (a) folder with one complete file returns one valid record with `source_file == "claim_complete.md"`; (b) three `.md` files return three records sorted by file name and `.txt` is not counted; (c) missing member ID gives an invalid record with `member_id: missing`; (d) empty file gives an invalid record and the extractor is not called for it; (e) extractor raising for one file marks only that file invalid and other files are still processed; (f) empty folder returns `files_read == 0`; (g) missing folder raises `FileNotFoundError`; (h) a file in a subfolder is not read

### Implementation for User Story 1

- [X] T012 [US1] Implement `run_intake(folder: Path, extract: Extractor) -> IntakeResponse` in `src/claims/agents/intake_agent.py` per contracts/agents.md: define `Extractor = Callable[[str], ClaimExtraction]`; list files directly in `folder` whose suffix lowercased is `.md`, skipping names starting with `.` or `~`, sorted by name; read as UTF-8; empty or unreadable file -> `invalid_record`; call `extract(text)` inside `try/except Exception` and on failure use `invalid_record(name, f"extraction failed: {type(exc).__name__}")`; otherwise `validate_extraction`; compute counts; raise `FileNotFoundError` if `folder` is not a directory. Never log claim contents. Module docstring describes the agent
- [X] T013 [US1] Implement `build_extractor(model: str, api_key: str, base_url: str | None) -> Extractor` in `src/claims/llm.py`: `ChatOpenAI(model=model, api_key=api_key, base_url=base_url, temperature=0)`, then `.with_structured_output(ClaimExtraction, method="function_calling")`; prompt tells the model it is extracting fields from one synthetic health insurance claim document, must copy values exactly as written, must leave a field empty when it is not present and must not guess. This is the only module that imports LangChain model code
- [X] T014 [P] [US1] Create synthetic sample claims in `documents/claims_intake/`: `claim_001.md` (labeled lines), `claim_002.md` (Markdown table layout), `claim_003.md` (headings layout), `claim_004.md` (missing member ID, so it shows as invalid). Use made-up names, IDs and NPIs only

**Checkpoint**: `uv run pytest tests/test_intake_agent.py` passes; User Story 1 is usable on its own from Python

---

## Phase 4: User Story 2 - Hand off and print the results (Priority: P2)

**Goal**: The Intake Agent's response flows through a LangGraph graph to the Output Agent, which prints each claim and a summary; one CLI command runs everything.

**Independent Test**: Call `run_output(prepared_response, write=collector)` with a hand-built `IntakeResponse` and check the text; run the graph with a fake extractor and check final state.

### Tests for User Story 2

- [X] T015 [P] [US2] Write tests in `tests/test_output_agent.py`: (a) two valid claims print two blocks starting `=== <source_file> (valid) ===` with indented JSON and end with `Summary: 2 files, 2 valid, 0 invalid`; (b) one valid and one invalid claim prints the invalid claim's `problems`; (c) an empty response prints `Summary: 0 files, 0 valid, 0 invalid`; (d) `run_output` returns the same text it passed to `write`
- [X] T016 [P] [US2] Write tests in `tests/test_graph.py`: build the graph with a fake extractor and a collecting `write`, invoke with `{"folder": <temp folder with fixtures>}`, and assert the final state has `intake_response` with the right counts and `printed` containing the summary line
- [X] T017 [P] [US2] Write tests in `tests/test_cli.py` for `main(argv)` with `build_extractor` and `load_settings` patched via `monkeypatch`: (a) missing folder prints `Error: folder not found: <path>` to stderr and returns 1; (b) `ConfigError` prints `Error: missing 'api-key' in .env` and returns 2; (c) valid folder returns 0 and stdout contains `Summary:`; (d) no argument uses `documents/claims_intake`

### Implementation for User Story 2

- [X] T018 [US2] Implement `run_output(response: IntakeResponse, write: Callable[[str], None] = print) -> str` in `src/claims/agents/output_agent.py` per contracts/cli.md: for each claim a header `=== {source_file} ({status}) ===` then `json.dumps(claim.model_dump(), indent=2)`, then `Summary: {files_read} files, {valid_count} valid, {invalid_count} invalid`; call `write` once with the full text and return it
- [X] T019 [US2] Implement `build_graph(extract: Extractor, write: Callable[[str], None] = print)` in `src/claims/graph.py`: `IntakeState` TypedDict with `folder: str`, `intake_response: IntakeResponse`, `printed: str`; node `intake` calls `run_intake(Path(state["folder"]), extract)`; node `output` calls `run_output(state["intake_response"], write)`; edges `START -> intake -> output -> END`; return the compiled graph
- [X] T020 [US2] Implement `main(argv: list[str] | None = None) -> int` in `src/claims/cli.py` with `argparse` (optional positional `folder`, default `documents/claims_intake`): check folder exists first (exit 1 with `Error: folder not found: <path>` on stderr), then `load_settings()` (exit 2 on `ConfigError`), then `build_extractor`, `build_graph(...).invoke({"folder": folder})`, return 0. Add `if __name__ == "__main__": raise SystemExit(main())` so `python -m claims.cli` works

**Checkpoint**: `uv run pytest` passes; `uv run python -m claims.cli` prints the sample claims (needs a valid `.env`)

---

## Phase 5: Polish & Cross-Cutting Concerns

- [X] T021 [P] Update `README.md` with a short "Claim intake" section: install (`uv sync`), `.env` keys (`model`, `api-key`, `base-url`), run command, test and lint commands (from quickstart.md)
- [X] T022 Run `uv run ruff format .` and `uv run ruff check .`; fix every reported issue in `src/` and `tests/`
- [X] T023 Run `uv run pytest` and confirm all tests pass without network access
- [X] T024 Run quickstart.md steps 3 and 5 by hand: default folder run, empty folder (exit 0, `0 files`), missing folder (exit 1); confirm no claim contents or API key appear in any log output. (2026-12-10: empty folder and missing folder checks pass; default-folder run reached OpenRouter but every file failed with OpenAIAuthenticationError, so a successful live extraction is not yet verified. After Phase 6 (Groq): 4 files, 3 valid, 1 invalid, matching the samples; only file names and error types are logged)

---

## Phase 6: Switch the model provider to Groq (plan update 2026-12-10)

**Purpose**: The `.env` key is a Groq API key. Replace the OpenAI-compatible client and the `base-url` setting with `ChatGroq` (see research.md section 2).

- [X] T025 In `pyproject.toml` replace dependency `langchain-openai` with `langchain-groq`, then run `uv sync` and confirm `uv run python -c "import langchain_groq"` succeeds
- [X] T026 [P] Update `src/claims/config.py`: `Settings` becomes `Settings(model: str, api_key: str)` (repr still masks the key); remove `base-url` handling; update `tests/test_config.py` (drop `test_loads_base_url`; add a test that an extra `base-url` key in `.env` is ignored)
- [X] T027 Update `src/claims/llm.py`: `build_extractor(model: str, api_key: str) -> Extractor` using `ChatGroq(model=model, api_key=api_key, temperature=0)` and `.with_structured_output(ClaimExtraction, method="function_calling")`; keep the same system prompt
- [X] T028 Update `src/claims/cli.py` to call `build_extractor(settings.model, settings.api_key)` and update `tests/test_cli.py` fake `Settings("m", "k")`
- [X] T029 [P] Update `README.md` Configure section: keys `model` and `api-key` (Groq API key) only; note that `base-url` is no longer used
- [X] T030 Run `uv run ruff format .`, `uv run ruff check .`, `uv run pytest`; all must pass

**Checkpoint**: then complete T024 (live run on `documents/claims_intake` returns extracted claims instead of authentication errors)

---

## Phase 7: Whole-file conversion, read-only input (spec revision FR-002, 2026-12-10)

**Purpose**: Prove that each `.md` file is converted as a whole into exactly one record and that the input folder is never changed. Spec FR-002: "A claim file MUST NOT be divided into multiple `.md` files or into multiple records, and the system MUST NOT create, split or modify any `.md` file in the input folder."

**Independent Test**: `uv run pytest tests/test_intake_agent.py` passes with the new tests, using a fake extractor (no LLM).

- [X] T031 [P] [US1] Create synthetic fixture `tests/fixtures/claim_long_sections.md`: one claim (claim ID `CLM-T005`) spread across several `##` headings, a Markdown table and a horizontal rule (`---`), so that a naive splitter would cut it into pieces
- [X] T032 [US1] Add test `test_long_file_is_one_record` in `tests/test_intake_agent.py`: copy `claim_long_sections.md` into `tmp_path`, run `run_intake` with a fake extractor that records every text it receives; assert the extractor was called exactly once, the text it received equals the file's full contents, and `response.files_read == 1` with one record whose `source_file == "claim_long_sections.md"`
- [X] T033 [US1] Add test `test_input_folder_is_not_modified` in `tests/test_intake_agent.py`: copy `claim_complete.md`, `claim_missing_member.md` and `claim_long_sections.md` into `tmp_path`, snapshot `{name: bytes}` for every file in the folder, run `run_intake`, and assert the folder holds the same file names with identical bytes (no files created, split, renamed or changed)
- [X] T034 Run `uv run ruff format .`, `uv run ruff check .` and `uv run pytest`; all must pass (no production code change is expected; if T032 or T033 fails, fix `src/claims/agents/intake_agent.py` so it reads each file once, whole, and never writes)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2)**: depends on Setup; blocks both stories
- **US1 (Phase 3)**: depends on Foundational
- **US2 (Phase 4)**: depends on Foundational; `test_output_agent.py` and `output_agent.py` do not need US1, but `graph.py` and `cli.py` import `run_intake` and `build_extractor` from US1
- **Polish (Phase 5)**: depends on US1 and US2
- **Groq switch (Phase 6)**: depends on Phase 5 code; T024 is verified after Phase 6
- **FR-002 tests (Phase 7)**: depends on US1 (`run_intake`); T031 before T032 and T033; T034 last

### Within Each Story

- Tests are written first and fail before the implementation task
- T007 before T008; T011 before T012; T015 before T018; T016 before T019; T017 before T020
- T012 before T019; T013 before T020

### Parallel Opportunities

- Setup: T003 alongside T001/T002
- Foundational: T005, T006, T007, T009 (different files)
- US1: T010 and T014 (fixtures and samples) alongside each other
- US2: T015, T016, T017 (different test files)
- Polish: T021 alongside T022
- Phase 7: T031 (fixture) can be written alongside reading the existing tests; T032 and T033 edit the same file, so run them in sequence

---

## Parallel Example: User Story 2

```bash
Task: "Write output agent tests in tests/test_output_agent.py"
Task: "Write graph tests in tests/test_graph.py"
Task: "Write CLI tests in tests/test_cli.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1 Setup, then Phase 2 Foundational
2. Phase 3 (US1): Intake Agent converts `.md` claims to validated records
3. Stop and validate with `uv run pytest`

### Incremental Delivery

1. Setup + Foundational: models, config, validation tested
2. US1: Intake Agent working and tested (MVP)
3. US2: Output Agent, LangGraph hand-off and CLI
4. Polish: README, lint, full test run, manual quickstart check

---

## Notes

- [P] tasks touch different files and have no dependency on incomplete tasks
- All sample and fixture claims are synthetic; never add real member data or PHI
- Never print or log the API key or claim contents outside the Output Agent's intended stdout
- Commit after each phase
