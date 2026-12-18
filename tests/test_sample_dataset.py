"""Tests for the 100-claim sample dataset rows (sample_reference_data.py)."""

import json
import sqlite3
from pathlib import Path

import pytest

from claims.agents.validation_agent import run_validation
from claims.json_claim import parse_json_claim
from claims.models import IntakeResponse
from claims.sample_reference_data import INVALID_CLAIMS
from claims.seed_reference import (
    create_schema,
    seed_adjudication_data,
    seed_claims_dataset,
    seed_demo_data,
    seed_sample_claim_data,
)
from claims.validation import validate_extraction

DATASET = Path(__file__).parents[1] / "assets" / "claims.json"


@pytest.fixture
def conn() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    create_schema(db)
    seed_demo_data(db)
    seed_sample_claim_data(db)
    seed_adjudication_data(db)
    seed_claims_dataset(db)
    return db


def test_dataset_rows_load_without_key_clashes(conn: sqlite3.Connection) -> None:
    count = lambda table: conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]  # noqa: E731
    assert count("patientDetails") == 3 + 96
    assert count("policyDetails") == 4 + 97
    assert count("providerDetails") == 4 + 29
    assert len(INVALID_CLAIMS) == 20


@pytest.mark.skipif(not DATASET.is_file(), reason="assets/claims.json not present")
def test_eighty_claims_valid_and_twenty_invalid(conn: sqlite3.Connection) -> None:
    claims = json.loads(DATASET.read_text(encoding="utf-8"))
    records = []
    for item in claims:
        extraction = parse_json_claim(json.dumps(item))
        assert extraction is not None
        records.append(validate_extraction(extraction, f"{item['claim_id']}.md"))
    assert all(record.intake.status == "valid" for record in records)  # format checks pass
    response = IntakeResponse(folder="assets", claims=records)
    results = run_validation(response, conn).claims
    invalid = {
        result.claim_id
        for result in results
        if any(section.status == "invalid" for section in result.sections)
    }
    assert len(results) == 100
    assert invalid == set(INVALID_CLAIMS)
