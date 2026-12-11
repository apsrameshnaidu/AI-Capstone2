"""Tests for the Output Agent using hand-built intake responses."""

from claims.agents.output_agent import run_output
from claims.models import ClaimRecord, IntakeResponse


def valid_claim(name: str) -> ClaimRecord:
    return ClaimRecord(source_file=name, claim_id="CLM-1", status="valid")


def response_with(*claims: ClaimRecord) -> IntakeResponse:
    valid = sum(1 for c in claims if c.status == "valid")
    return IntakeResponse(
        folder="x",
        claims=list(claims),
        files_read=len(claims),
        valid_count=valid,
        invalid_count=len(claims) - valid,
    )


def test_two_valid_claims() -> None:
    lines: list[str] = []
    text = run_output(response_with(valid_claim("a.md"), valid_claim("b.md")), lines.append)
    assert "=== a.md (valid) ===" in text
    assert "=== b.md (valid) ===" in text
    assert '  "claim_id": "CLM-1"' in text
    assert text.rstrip().endswith("Summary: 2 files, 2 valid, 0 invalid")


def test_invalid_claim_shows_problems() -> None:
    bad = ClaimRecord(source_file="bad.md", status="invalid", problems=["member_id: missing"])
    text = run_output(response_with(valid_claim("a.md"), bad), lambda _: None)
    assert "=== bad.md (invalid) ===" in text
    assert "member_id: missing" in text
    assert "Summary: 2 files, 1 valid, 1 invalid" in text


def test_empty_response() -> None:
    text = run_output(response_with(), lambda _: None)
    assert text.strip() == "Summary: 0 files, 0 valid, 0 invalid"


def test_returns_what_it_writes() -> None:
    written: list[str] = []
    text = run_output(response_with(valid_claim("a.md")), written.append)
    assert written == [text]
