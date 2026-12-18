"""Tests for the adjudication database (claims.db) helpers."""

import sqlite3
from pathlib import Path

import pytest

from claims import adjudication_db as db
from claims.adjudication_models import AdjudicatedClaim, AdjudicationResult, PaymentRecord
from claims.models import Adjudication, ClaimRecord, IntakeInfo, LineItem, Totals


def adjudicated(outcome: str = "pay") -> AdjudicatedClaim:
    claim = ClaimRecord(
        intake=IntakeInfo(source_file="a.md", status="valid"),
        claim_id="CLM-1",
        currency="INR",
        line_items=[
            LineItem(
                line_number=1,
                total_charge=100.0,
                adjudication=Adjudication(
                    allowed_amount=90.0,
                    deductible_applied=10.0,
                    copay_applied=8.0,
                    plan_paid=72.0,
                    patient_responsibility=18.0,
                    adjustment_reason_codes=["CO-45", "PR-1", "PR-2"],
                ),
            )
        ],
        totals=Totals(
            total_billed=100.0,
            total_allowed=90.0,
            total_plan_paid=72.0,
            total_patient_responsibility=18.0,
        ),
    )
    result = AdjudicationResult(outcome=outcome, decided_at="2026-12-17T10:00:00")
    return AdjudicatedClaim(claim=claim, result=result)


@pytest.fixture
def conn() -> sqlite3.Connection:
    return db.connect_claims_db(":memory:")


def test_file_database_is_created(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "claims.db"
    db.connect_claims_db(path).close()
    assert path.is_file()


def test_record_final_and_is_final(conn: sqlite3.Connection) -> None:
    assert not db.is_final(conn, "CLM-1")
    db.record_final(conn, adjudicated())
    assert db.is_final(conn, "CLM-1")
    line = conn.execute('SELECT plan_paid, reason_codes FROM "adjudicationLines"').fetchone()
    assert line == (72.0, "CO-45,PR-1,PR-2")


def test_pend_is_not_a_final_outcome(conn: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="final"):
        db.record_final(conn, adjudicated("pend"))


def test_review_task_lifecycle(conn: sqlite3.Connection) -> None:
    db.open_review(conn, "CLM-2", ["PRIOR_AUTH line 1"], 495.0, "INR")
    assert db.has_open_review(conn, "CLM-2")
    pending = db.list_open_reviews(conn)
    assert [item.claim_id for item in pending] == ["CLM-2"]
    assert pending[0].pend_reasons == ["PRIOR_AUTH line 1"]
    db.open_review(conn, "CLM-2", ["again"], 1.0, "INR")  # reopening keeps one task
    assert len(db.list_open_reviews(conn)) == 1
    db.resolve_review(conn, "CLM-2", "pay", "ok", "demo")
    assert not db.has_open_review(conn, "CLM-2")
    assert db.list_open_reviews(conn) == []


def test_accumulator_adds_per_policy_and_year(conn: sqlite3.Connection) -> None:
    assert db.deductible_used(conn, "POL-1", 2026) == 0.0
    db.add_deductible(conn, "POL-1", 2026, 400.0)
    db.add_deductible(conn, "POL-1", 2026, 100.0)
    assert db.deductible_used(conn, "POL-1", 2026) == 500.0
    assert db.deductible_used(conn, "POL-1", 2025) == 0.0


def test_audit_log_records_steps(conn: sqlite3.Connection) -> None:
    db.audit(conn, "CLM-1", "decide", "auto", "pay")
    assert conn.execute('SELECT step, actor, detail FROM "auditLog"').fetchone() == (
        "decide",
        "auto",
        "pay",
    )


def test_payment_and_remittance_are_stored_with_the_outcome(conn: sqlite3.Connection) -> None:
    item = adjudicated()
    item.result.payment = PaymentRecord(
        payment_id="PAY-CLM-1",
        claim_id="CLM-1",
        payee_type="member",
        payee_id="PAT-1",
        amount=72.0,
        currency="INR",
        status="instructed",
        created_at="2026-12-17T10:00:00",
    )
    item.result.remittance_file = "remittances/remittance-CLM-1.json"
    db.record_final(conn, item)
    assert conn.execute('SELECT payee_type, amount, status FROM "payments"').fetchone() == (
        "member",
        72.0,
        "instructed",
    )
    assert conn.execute('SELECT payment_id, file_path FROM "remittances"').fetchone() == (
        "PAY-CLM-1",
        "remittances/remittance-CLM-1.json",
    )


def test_reject_has_remittance_without_payment(conn: sqlite3.Connection) -> None:
    item = adjudicated("reject")
    item.result.remittance_file = "r.json"
    db.record_final(conn, item)
    assert conn.execute('SELECT COUNT(*) FROM "payments"').fetchone()[0] == 0
    assert conn.execute('SELECT payment_id FROM "remittances"').fetchone() == (None,)
