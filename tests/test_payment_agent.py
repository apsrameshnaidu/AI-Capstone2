"""Tests for the Payment Agent: settlement instructions and remittance advice."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from claims.agents.adjudication_agent import adjudicate
from claims.agents.payment_agent import (
    PayeeRequired,
    build_remittance,
    save_remittance,
    settle,
)
from tests.adjudication_factories import claims_db, make_claim, reference_db

FIXED = datetime(2026, 12, 17, 10, 0, 0)


@pytest.fixture
def ref():
    return reference_db()


@pytest.fixture
def paid(ref):
    return adjudicate(make_claim(), ref, claims_db())


@pytest.fixture
def rejected(ref):
    claim = make_claim(
        [("93000", 600.0, [1])], policy_number="POL-IND-000002", patient_id="PAT-20001"
    )
    return adjudicate(claim, ref, claims_db())


# --- Settlement (US1) -------------------------------------------------------------------


def test_reimbursement_pays_member(paid) -> None:
    payment = settle(paid, "reimbursement", now=lambda: FIXED)
    assert payment.payment_id == "PAY-CLM-T-1"
    assert (payment.payee_type, payment.payee_id) == ("member", "PAT-10492")
    assert (payment.amount, payment.currency, payment.status) == (495.0, "INR", "instructed")
    assert payment.created_at == "2026-12-17T10:00:00"


def test_cashless_pays_provider(paid) -> None:
    payment = settle(paid, "cashless")
    assert (payment.payee_type, payment.payee_id) == ("provider", "PRV-5555")


def test_zero_amount_is_no_payment_due(paid) -> None:
    paid.claim.totals.total_plan_paid = 0.0
    assert settle(paid, "reimbursement").status == "no_payment_due"


def test_reject_has_no_payment(rejected) -> None:
    assert settle(rejected, "reimbursement") is None


def test_reviewer_payee_overrides_unknown_mode(paid) -> None:
    payment = settle(paid, None, payee_override="provider")
    assert payment.payee_type == "provider"


def test_unknown_mode_without_payee_is_refused(paid) -> None:
    with pytest.raises(PayeeRequired):
        settle(paid, "bank transfer")


# --- Remittance (US2) -------------------------------------------------------------------


def test_pay_remittance_content(paid, ref) -> None:
    paid.result.payment = settle(paid, "reimbursement")
    remittance = build_remittance(paid, ref)
    assert remittance["document"] == "remittance advice (simplified, not X12 835)"
    assert "835" not in remittance["document"].replace("not X12 835", "")
    assert (remittance["payee_type"], remittance["payee_id"]) == ("member", "PAT-10492")
    assert remittance["payment_id"] == "PAY-CLM-T-1"
    second = remittance["lines"][1]
    assert second["service_code"] == "87880"
    assert (second["billed"], second["allowed"], second["plan_paid"]) == (950.0, 950.0, 495.0)
    assert second["reason_codes"] == [
        {"code": "PR-1", "description": "Deductible amount"},
        {"code": "PR-2", "description": "Coinsurance amount"},
    ]
    assert remittance["totals"]["total_plan_paid"] == 495.0


def test_reject_remittance_has_no_payment(rejected, ref) -> None:
    remittance = build_remittance(rejected, ref)
    assert remittance["outcome"] == "reject"
    assert remittance["payee_type"] is None and remittance["payment_id"] is None
    assert remittance["totals"]["total_plan_paid"] == 0.0
    assert remittance["lines"][0]["reason_codes"][0]["code"] == "CO-204"


def test_unknown_reason_code_is_labelled(paid, ref) -> None:
    paid.claim.line_items[0].adjudication.adjustment_reason_codes = ["XX-99"]
    remittance = build_remittance(paid, ref)
    assert remittance["lines"][0]["reason_codes"] == [
        {"code": "XX-99", "description": "unknown reason code"}
    ]


def test_save_never_overwrites(paid, ref, tmp_path: Path) -> None:
    remittance = build_remittance(paid, ref)
    first = save_remittance(remittance, tmp_path)
    second = save_remittance(remittance, tmp_path)
    assert first.name == "remittance-CLM-T-1.json"
    assert second.name == "remittance-CLM-T-1-1.json"
    assert json.loads(first.read_text(encoding="utf-8"))["claim_id"] == "CLM-T-1"
