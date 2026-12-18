"""Tests for the adjudication run report and console summary."""

from datetime import datetime
from pathlib import Path

from claims.adjudication_models import (
    AdjudicatedClaim,
    AdjudicationResult,
    MedicalReview,
    PaymentRecord,
    SkippedClaim,
)
from claims.adjudication_report import (
    adjudication_summary,
    build_adjudication_report,
    save_adjudication_report,
)
from claims.models import ClaimRecord, IntakeInfo, Totals

FIXED = datetime(2026, 12, 17, 10, 15, 0)


def done(
    claim_id: str,
    outcome: str,
    plan_paid: float = 0.0,
    currency: str = "INR",
    method: str = "rules",
    pend_reasons: list[str] | None = None,
) -> AdjudicatedClaim:
    claim = ClaimRecord(
        intake=IntakeInfo(source_file=f"{claim_id}.md", status="valid"),
        claim_id=claim_id,
        currency=currency,
        totals=Totals(total_plan_paid=plan_paid),
    )
    result = AdjudicationResult(
        outcome=outcome,
        decided_at="2026-12-17T10:00:00",
        pend_reasons=pend_reasons or [],
        medical_review=MedicalReview(method=method),
    )
    return AdjudicatedClaim(claim=claim, result=result)


def sample_report():
    claims = [
        done("CLM-1", "pay", 495.0),
        done("CLM-2", "pay", 100.5, currency="USD", method="groq"),
        done("CLM-3", "pend", 270.0, pend_reasons=["PRIOR_AUTH line 1 (prior auth)"]),
        done("CLM-4", "reject"),
    ]
    skipped = [SkippedClaim(source_file="claim2.md", reason="failed validation")]
    return build_adjudication_report(claims, skipped, claims_folder="in", now=lambda: FIXED)


def test_totals_plan_paid_and_groq_usage() -> None:
    report = sample_report()
    totals = report.totals
    assert (totals.claims, totals.pay, totals.pend, totals.reject, totals.skipped) == (
        4,
        2,
        1,
        1,
        1,
    )
    assert report.plan_paid_by_currency == {"INR": 495.0, "USD": 100.5}  # pend not counted
    assert report.groq_api_used is True
    assert report.groq_calls == 1


def test_summary_matches_contract() -> None:
    report = sample_report()
    text = adjudication_summary(report, Path("r.json"))
    assert text.splitlines() == [
        "Adjudication:",
        "Total claims: 4",
        "Pay: 2",
        "Pend: 1",
        "Reject: 1",
        "Skipped: 1",
        "Plan paid: INR 495.00, USD 100.50",
        "Groq API used: yes (1 of 4 claims)",
        "Pended claims:",
        "  CLM-3: PRIOR_AUTH line 1 (prior auth)",
        "Skipped claims:",
        "  claim2.md: failed validation",
        "Adjudication report saved: r.json",
    ]


def test_summary_omits_empty_blocks() -> None:
    report = build_adjudication_report([done("CLM-4", "reject")], [], claims_folder="in")
    text = adjudication_summary(report, Path("r.json"))
    assert "Plan paid: none" in text
    assert "Groq API used: no" in text
    assert "Pended claims:" not in text
    assert "Skipped claims:" not in text


def test_save_never_overwrites(tmp_path: Path) -> None:
    report = sample_report()
    first = save_adjudication_report(report, tmp_path, lambda: FIXED)
    second = save_adjudication_report(report, tmp_path, lambda: FIXED)
    assert first.name == "adjudication-report-20261217-101500.json"
    assert second.name == "adjudication-report-20261217-101500-1.json"
    assert '"plan_paid_by_currency"' in first.read_text(encoding="utf-8")


def payment(claim_id: str, amount: float) -> PaymentRecord:
    return PaymentRecord(
        payment_id=f"PAY-{claim_id}",
        claim_id=claim_id,
        payee_type="member",
        amount=amount,
        currency="INR",
        status="instructed" if amount else "no_payment_due",
        created_at="2026-12-17T10:00:00",
    )


def test_summary_counts_payments_and_names_remittances_folder() -> None:
    paid, zero = done("CLM-1", "pay", 495.0), done("CLM-5", "pay", 0.0)
    paid.result.payment, zero.result.payment = payment("CLM-1", 495.0), payment("CLM-5", 0.0)
    report = build_adjudication_report(
        [paid, zero], [], claims_folder="in", remittances_folder="remittances"
    )
    assert (report.payments_instructed, report.payments_no_payment_due) == (1, 1)
    text = adjudication_summary(report, Path("r.json"))
    assert "Payments: 1 instructed, 1 no payment due" in text
    assert "Remittances: remittances" in text
