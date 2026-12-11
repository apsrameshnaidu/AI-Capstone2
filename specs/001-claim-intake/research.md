# Research: Claim Intake Agents

## 1. Loading the model and API key from `.env`

- **Decision**: Read `.env` with `dotenv_values()` from `python-dotenv` and use the keys `model` and `groq-api-key` (the Groq API key; `api-key` is accepted as a fallback for older files). Any other keys in `.env` (for example a leftover `base-url`) are ignored.
- **Rationale**: The existing `.env` uses lowercase keys and a hyphen (`api-key`), which is not a valid shell variable name. `dotenv_values()` returns a dict, so the hyphenated key works without renaming. If either key is missing, the CLI stops with a clear message that names the missing key (never its value).
- **Alternatives considered**: `load_dotenv()` plus `os.environ` (works, but puts the key into the process environment for no benefit); renaming keys to `MODEL` / `API_KEY` (cleaner, but changes the user's file).

## 2. Creating the chat model

- **Decision**: Use `ChatGroq(model=model, api_key=api_key, temperature=0)` from `langchain-groq`. The model in `.env` is `openai/gpt-oss-120b`, which Groq serves under that exact name. Structured output uses `with_structured_output(ClaimExtraction, method="json_schema")`. Function calling was tried first, but the model sometimes called the tool `claim_extraction` instead of the registered `ClaimExtraction`, and Groq rejected the call (`400 tool_use_failed`); json_schema mode has no tool name and passed 12 of 12 live calls.
- **Rationale**: The user confirmed the key is a Groq key. `ChatGroq` knows Groq's endpoint, so no base URL setting is needed and a wrong URL cannot cause authentication failures.
- **Alternatives considered**: `ChatOpenAI` with `base-url=https://api.groq.com/openai/v1` (works, but adds a setting that can be wrong: the first live run failed with `OpenAIAuthenticationError` because `base-url` pointed at OpenRouter while the key is a Groq key); `init_chat_model("groq:...")` (same result with less explicit code).

## 3. Converting Markdown to JSON

- **Decision**: `chat_model.with_structured_output(ClaimExtraction)` where `ClaimExtraction` is a Pydantic model with every claim field optional. The prompt tells the model to copy values exactly as written, leave a field empty when it is not in the document and never guess.
- **Rationale**: Claim files may use labeled lines, headings or tables. An LLM handles layout variety; structured output guarantees the result fits the schema.
- **Alternatives considered**: Regex or Markdown parsing (brittle across layouts); asking for raw JSON text and parsing it (more failure modes).

## 4. Validation

- **Decision**: Validation is plain Python in `validation.py`, run after extraction: required fields present (claim ID, member ID, provider ID, date of service, at least one procedure code, billed amount), dates parse as real dates and become `YYYY-MM-DD`, billed amount is a non-negative number, provider ID is 10 digits.
- **Rationale**: Constitution says rules that can be code should be code. It also makes validation testable without an LLM.

## 5. Connecting the two agents

- **Decision**: LangGraph `StateGraph` with state `{folder, intake_response, printed}` and two nodes, `intake` then `output`, then `END`. Each node calls the matching agent function.
- **Rationale**: Gives the explicit hand-off the spec asks for (FR-007) and is the natural place to add an adjudication node later.
- **Alternatives considered**: Calling one function after the other in `cli.py` (simpler, but the user asked for LangGraph); a ReAct tool-calling agent (unneeded: the steps are fixed, not chosen by the model).

## 6. Testing without a live LLM

- **Decision**: `run_intake(folder, extract)` takes the extractor as an argument. Tests pass a fake function that returns a fixed `ClaimExtraction` (or raises, to test the "model unavailable" case). The graph builder also accepts the extractor, so the graph test is offline too.
- **Rationale**: Meets constitution Principle III with no mocking library and no network.

## 7. Tooling

- **Decision**: `pyproject.toml` managed with `uv` (already used in the README). Dev tools: `pytest`, `ruff`.
- **Rationale**: Matches the existing setup; one file for dependencies and tool config.
