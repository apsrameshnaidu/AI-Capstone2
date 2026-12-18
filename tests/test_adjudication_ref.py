"""Tests for the read-only adjudication reference lookups."""

import sqlite3

import pytest

from claims import adjudication_ref as ref
from claims.reference_db import ReferenceDbError
from claims.seed_reference import create_schema, seed_adjudication_data, seed_demo_data


@pytest.fixture
def conn() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    create_schema(db)
    seed_demo_data(db)
    seed_adjudication_data(db)
    return db


def test_schema_check_passes_on_seeded_database(conn: sqlite3.Connection) -> None:
    ref.check_adjudication_schema(conn)


def test_schema_check_names_missing_table_and_seed_hint(conn: sqlite3.Connection) -> None:
    conn.execute('DROP TABLE "feeSchedule"')
    with pytest.raises(ReferenceDbError, match="feeSchedule.*seed_reference --force"):
        ref.check_adjudication_schema(conn)


def test_diagnosis_and_procedure_lookups(conn: sqlite3.Connection) -> None:
    assert ref.diagnosis(conn, "J06.9")["billable"] == 1
    assert ref.diagnosis(conn, "J06")["billable"] == 0
    assert ref.diagnosis(conn, "ZZZ") is None
    assert ref.procedure(conn, "CPT", "87880")["category"] == "lab"
    assert ref.procedure(conn, "CPT", "00000") is None


def test_consistency_fee_benefit_exclusion(conn: sqlite3.Connection) -> None:
    assert set(ref.consistency_prefixes(conn, "87880")) == {"J0", "R50"}
    assert ref.consistency_prefixes(conn, "99213") == []
    assert ref.fee(conn, "CPT", "99213", "INR") == 1100.0
    assert ref.fee(conn, "CPT", "99213", "EUR") is None
    benefit = ref.benefit(conn, "Comprehensive Care Plus", "imaging")
    assert benefit["prior_auth_required"] == 1
    assert ref.benefit(conn, "Unknown Plan", "lab") is None
    assert ref.exclusion(conn, "Comprehensive Care Plus", "15780") == (
        "Cosmetic procedures are excluded"
    )
    assert ref.exclusion(conn, "Comprehensive Care Plus", "99213") is None


def test_decision_rule_and_reason_description(conn: sqlite3.Connection) -> None:
    assert ref.decision_rule(conn, "PRIOR_AUTH") == ("pend", "CO-197")
    assert ref.reason_description(conn, "PR-1") == "Deductible amount"
    assert ref.reason_description(conn, "XX-99") is None
    with pytest.raises(ReferenceDbError, match="NOPE"):
        ref.decision_rule(conn, "NOPE")
