"""Tests for reading JSON claim files without the AI model."""

import json
from pathlib import Path

from claims.json_claim import parse_json_claim

FIXTURES = Path(__file__).parent / "fixtures"
JSON_TEXT = (FIXTURES / "claim_json.md").read_text(encoding="utf-8")


def test_json_claim_is_parsed() -> None:
    extraction = parse_json_claim(JSON_TEXT)
    assert extraction is not None
    assert extraction.claim_id == "CLM-2026-00001"
    assert extraction.patient.patient_id == "PAT-10492"
    assert extraction.patient.policy.policy_number == "POL-IND-000001"
    assert extraction.provider.address.city == "Hyderabad"
    assert len(extraction.diagnoses) == 2
    assert len(extraction.line_items) == 2


def test_values_become_text_as_written() -> None:
    extraction = parse_json_claim(JSON_TEXT)
    assert extraction.provider.in_network == "true"
    assert extraction.patient.policy.copay_percentage == "10"
    assert extraction.line_items[0].diagnosis_pointers == ["1", "2"]
    assert extraction.total_billed == "2150.0"


def test_adjudication_fields_are_not_copied() -> None:
    extraction = parse_json_claim(JSON_TEXT)
    dumped = extraction.model_dump()
    assert "status" not in dumped
    assert "adjudication" not in dumped["line_items"][0]


def test_fenced_json_block_is_parsed() -> None:
    fenced = f"```json\n{JSON_TEXT.strip()}\n```\n"
    extraction = parse_json_claim(fenced)
    assert extraction is not None
    assert extraction.claim_id == "CLM-2026-00001"


def test_free_text_returns_none() -> None:
    text = (FIXTURES / "claim_complete.md").read_text(encoding="utf-8")
    assert parse_json_claim(text) is None


def test_json_that_is_not_a_claim_object_returns_none() -> None:
    assert parse_json_claim("[1, 2, 3]") is None
    assert parse_json_claim(json.dumps({"patient": "not an object"})) is None


def test_fenced_block_with_heading_and_notes_is_parsed() -> None:
    text = (
        "# Claim CLM-2026-88490\n\nSubmitted by the provider portal.\n\n"
        f"```json\n{JSON_TEXT.strip()}\n```\n\nEnd of claim.\n"
    )
    extraction = parse_json_claim(text)
    assert extraction is not None
    assert extraction.claim_id == "CLM-2026-00001"


def test_two_fenced_blocks_go_to_the_model() -> None:
    block = f"```json\n{JSON_TEXT.strip()}\n```"
    assert parse_json_claim(f"# Two claims\n\n{block}\n\n{block}\n") is None
