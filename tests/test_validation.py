"""Tests for claim validation rules."""

from claims.models import ClaimExtraction
from claims.validation import invalid_record, validate_extraction


def make_extraction(**overrides: object) -> ClaimExtraction:
    data = {
        "claim_id": "CLM-1001",
        "member_id": "MBR-0001",
        "member_name": "Test Member",
        "member_dob": "1980-01-15",
        "provider_name": "Sample Clinic",
        "provider_npi": "1234567890",
        "date_of_service": "2026-03-15",
        "diagnosis_codes": ["J02.9"],
        "procedure_codes": ["99213"],
        "billed_amount": "$1,250.00",
    }
    data.update(overrides)
    return ClaimExtraction(**data)


def test_complete_extraction_is_valid() -> None:
    record = validate_extraction(make_extraction(), "claim.md")
    assert record.status == "valid"
    assert record.problems == []
    assert record.source_file == "claim.md"
    assert record.billed_amount == 1250.0


def test_missing_member_id() -> None:
    record = validate_extraction(make_extraction(member_id=None), "claim.md")
    assert record.status == "invalid"
    assert "member_id: missing" in record.problems


def test_missing_procedure_codes() -> None:
    record = validate_extraction(make_extraction(procedure_codes=[]), "claim.md")
    assert "procedure_codes: missing" in record.problems


def test_bad_billed_amounts() -> None:
    for amount in ("abc", "-5"):
        record = validate_extraction(make_extraction(billed_amount=amount), "claim.md")
        assert record.status == "invalid"
        assert any(p.startswith("billed_amount:") for p in record.problems)


def test_impossible_date_is_invalid() -> None:
    record = validate_extraction(make_extraction(date_of_service="02/30/2026"), "claim.md")
    assert any(p.startswith("date_of_service:") for p in record.problems)


def test_date_formats_are_normalized() -> None:
    for written in ("03/15/2026", "2026-03-15", "March 15, 2026"):
        record = validate_extraction(make_extraction(date_of_service=written), "claim.md")
        assert record.date_of_service == "2026-03-15"


def test_short_npi_is_invalid() -> None:
    record = validate_extraction(make_extraction(provider_npi="12345"), "claim.md")
    assert any(p.startswith("provider_npi:") for p in record.problems)


def test_invalid_record() -> None:
    record = invalid_record("empty.md", "file is empty")
    assert record.status == "invalid"
    assert record.problems == ["file is empty"]
    assert record.claim_id is None
