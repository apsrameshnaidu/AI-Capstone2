"""Intake Agent: reads Markdown claim files from a folder and returns validated claim records.

The agent is plain Python. A file that already holds the claim as JSON is read directly, with
no AI model call. Any other file goes to the field extractor (normally an LLM), which is passed
in so the agent can be tested offline with a fake one; it may be None when no model is
configured, and then only JSON claim files can be read. Claim contents are never logged.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from claims.json_claim import parse_json_claim
from claims.models import ClaimExtraction, ClaimRecord, IntakeResponse
from claims.validation import invalid_record, validate_extraction

Extractor = Callable[[str], ClaimExtraction]
ReadMethod = Literal["json", "groq"]

NO_MODEL_REASON = "file is not JSON and no AI model is configured (set model and groq-api-key)"

logger = logging.getLogger(__name__)


def find_claim_files(folder: Path) -> list[Path]:
    """Return `.md` files directly in `folder`, sorted, skipping names starting `.` or `~`."""
    return sorted(
        (
            path
            for path in folder.iterdir()
            if path.is_file()
            and path.suffix.lower() == ".md"
            and not path.name.startswith((".", "~"))
        ),
        key=lambda path: path.name,
    )


def _with_read_method(record: ClaimRecord, method: ReadMethod) -> ClaimRecord:
    """Record how the file was read; a failed model call still counts as `groq`."""
    record.intake.read_method = method
    return record


def process_file(path: Path, extract: Extractor | None) -> ClaimRecord:
    """Turn one claim file into a ClaimRecord. Never raises for a bad file.

    JSON claim files are parsed directly; other files are sent to `extract`.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return invalid_record(path.name, f"file could not be read: {type(exc).__name__}")
    if not text.strip():
        return invalid_record(path.name, "file is empty")
    extraction = parse_json_claim(text)
    if extraction is not None:
        return _with_read_method(validate_extraction(extraction, path.name), "json")
    if extract is None:
        return invalid_record(path.name, NO_MODEL_REASON)
    try:
        extraction = extract(text)
    except Exception as exc:  # one bad file must not stop the run
        logger.warning("Extraction failed for %s: %s", path.name, type(exc).__name__)
        record = invalid_record(path.name, f"extraction failed: {type(exc).__name__}")
        return _with_read_method(record, "groq")
    return _with_read_method(validate_extraction(extraction, path.name), "groq")


def run_intake(folder: Path, extract: Extractor | None) -> IntakeResponse:
    """Read every claim file in `folder` and return an IntakeResponse."""
    if not folder.is_dir():
        raise FileNotFoundError(f"folder not found: {folder}")
    claims = [process_file(path, extract) for path in find_claim_files(folder)]
    valid = sum(1 for claim in claims if claim.intake.status == "valid")
    return IntakeResponse(
        folder=str(folder),
        claims=claims,
        files_read=len(claims),
        valid_count=valid,
        invalid_count=len(claims) - valid,
    )
