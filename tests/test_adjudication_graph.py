"""Tests for the per-claim adjudication graph: pause with interrupt and resume."""

import json
import sqlite3
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver

from claims import adjudication_db as cdb
from claims.adjudication_graph import (
    NotPendingError,
    adjudicate_claim,
    build_adjudication_graph,
    resume_claim,
)
from claims.agents.payment_agent import PayeeRequired
from tests.adjudication_factories import claims_db, make_claim, reference_db


@pytest.fixture
def env(tmp_path: Path):
    ref, claims = reference_db(), claims_db()
    remittances = tmp_path / "remittances"
    graph = build_adjudication_graph(
        ref, claims, reviewer=None, checkpointer=MemorySaver(), remittances_folder=remittances
    )
    return {"ref": ref, "claims": claims, "graph": graph, "remittances": remittances}


def test_clean_claim_is_paid_recorded_and_accumulated(env) -> None:
    done = adjudicate_claim(env["graph"], make_claim())
    assert done.result.outcome == "pay"
    assert cdb.is_final(env["claims"], "CLM-T-1")
    assert cdb.deductible_used(env["claims"], "POL-IND-000001", 2026) == 1500.0


def test_prior_auth_claim_pauses_with_open_review(env) -> None:
    done = adjudicate_claim(env["graph"], make_claim([("71046", 1800.0, [1])]))
    assert done.result.outcome == "pend"
    assert not cdb.is_final(env["claims"], "CLM-T-1")
    pending = cdb.list_open_reviews(env["claims"])
    assert pending[0].claim_id == "CLM-T-1"
    assert "PRIOR_AUTH line 1 (prior authorization required)" in pending[0].pend_reasons
    assert pending[0].proposed_plan_paid == 270.0  # 1800 - 1500 deductible - 30 copay


def test_resume_pay_reprices_with_current_deductible(env) -> None:
    adjudicate_claim(env["graph"], make_claim([("71046", 1800.0, [1])]))
    cdb.add_deductible(env["claims"], "POL-IND-000001", 2026, 1500.0)  # used meanwhile
    done = resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", "auth on file", "demo")
    assert done.result.outcome == "pay"
    assert done.result.decided_by == "reviewer"
    assert done.result.reviewer_note == "auth on file"
    assert done.claim.totals.total_plan_paid == 1620.0  # no deductible left, 10% copay
    assert not cdb.has_open_review(env["claims"], "CLM-T-1")
    assert cdb.is_final(env["claims"], "CLM-T-1")


def test_resume_reject_denies_every_line(env) -> None:
    adjudicate_claim(env["graph"], make_claim([("71046", 1800.0, [1])]))
    done = resume_claim(env["graph"], env["claims"], "CLM-T-1", "reject", "no auth", "demo")
    assert done.result.outcome == "reject"
    assert done.claim.line_items[0].adjudication.adjustment_reason_codes == ["CO-197"]
    assert done.claim.totals.total_plan_paid == 0.0
    assert cdb.deductible_used(env["claims"], "POL-IND-000001", 2026) == 0.0


def test_amount_over_limit_pends(env) -> None:
    done = adjudicate_claim(env["graph"], make_claim([("99213", 60000.0, [1])]))
    assert done.result.outcome == "pend"
    assert "AMOUNT_LIMIT (amount over review limit)" in done.result.pend_reasons


def test_reviewer_pay_with_no_fee_rate_uses_billed(env) -> None:
    claim = make_claim([("99213", 200.0, [1])], currency="EUR")  # no EUR fee schedule
    assert adjudicate_claim(env["graph"], claim).result.outcome == "pend"
    done = resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", None, "demo")
    assert done.claim.line_items[0].adjudication.allowed_amount == 200.0


def test_resume_refused_when_not_pending(env) -> None:
    adjudicate_claim(env["graph"], make_claim())
    with pytest.raises(NotPendingError):
        resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", None, "demo")
    with pytest.raises(NotPendingError):
        resume_claim(env["graph"], env["claims"], "CLM-NOPE", "pay", None, "demo")


def test_invalid_decision_is_refused(env) -> None:
    adjudicate_claim(env["graph"], make_claim([("71046", 1800.0, [1])]))
    with pytest.raises(ValueError, match="pay or reject"):
        resume_claim(env["graph"], env["claims"], "CLM-T-1", "maybe", None, "demo")
    assert cdb.has_open_review(env["claims"], "CLM-T-1")


def test_reference_connection_is_not_written(env) -> None:
    before = env["ref"].total_changes
    adjudicate_claim(env["graph"], make_claim())
    assert env["ref"].total_changes == before
    assert isinstance(env["ref"], sqlite3.Connection)


# --- Settlement and remittance (feature 004) --------------------------------------------


def test_paid_claim_gets_payment_and_remittance(env) -> None:
    done = adjudicate_claim(env["graph"], make_claim())
    payment = done.result.payment
    assert (payment.payee_type, payment.payee_id, payment.amount) == ("member", "PAT-10492", 495.0)
    remittance = Path(done.result.remittance_file)
    assert remittance.parent == env["remittances"]
    assert json.loads(remittance.read_text(encoding="utf-8"))["payment_id"] == "PAY-CLM-T-1"
    stored = env["claims"].execute('SELECT amount FROM "payments"').fetchone()
    assert stored == (495.0,)
    assert env["claims"].execute('SELECT COUNT(*) FROM "remittances"').fetchone()[0] == 1


def test_rejected_claim_gets_remittance_without_payment(env) -> None:
    claim = make_claim(
        [("93000", 600.0, [1])], policy_number="POL-IND-000002", patient_id="PAT-20001"
    )
    done = adjudicate_claim(env["graph"], claim)
    assert done.result.outcome == "reject"
    assert done.result.payment is None
    assert Path(done.result.remittance_file).is_file()
    assert env["claims"].execute('SELECT COUNT(*) FROM "payments"').fetchone()[0] == 0


def unknown_mode_claim(env):
    env["ref"].execute(
        'UPDATE "policyDetails" SET settlement_mode = NULL WHERE policy_number = ?',
        ("POL-IND-000003",),
    )
    return make_claim(
        [("99213", 500.0, [1])], policy_number="POL-IND-000003", patient_id="PAT-30002"
    )


def test_unknown_settlement_mode_pends_and_needs_payee(env) -> None:
    done = adjudicate_claim(env["graph"], unknown_mode_claim(env))
    assert done.result.outcome == "pend"
    assert "SETTLEMENT_MODE (settlement mode unknown)" in done.result.pend_reasons
    with pytest.raises(PayeeRequired):
        resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", None, "demo")
    assert cdb.has_open_review(env["claims"], "CLM-T-1")  # nothing changed
    assert not cdb.is_final(env["claims"], "CLM-T-1")
    done = resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", None, "demo", "member")
    assert done.result.payment.payee_type == "member"
    assert done.result.payment.payee_id == "PAT-30002"


def test_reject_of_unknown_mode_needs_no_payee(env) -> None:
    adjudicate_claim(env["graph"], unknown_mode_claim(env))
    done = resume_claim(env["graph"], env["claims"], "CLM-T-1", "reject", None, "demo")
    assert done.result.outcome == "reject"
    assert done.result.payment is None


def test_invalid_payee_is_refused(env) -> None:
    adjudicate_claim(env["graph"], unknown_mode_claim(env))
    with pytest.raises(ValueError, match="provider or member"):
        resume_claim(env["graph"], env["claims"], "CLM-T-1", "pay", None, "demo", "bank")
