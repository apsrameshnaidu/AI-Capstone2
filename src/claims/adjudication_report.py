"""Adjudication run report: build, save (never overwrite) and the console summary.

Only claim IDs, file names, outcomes, amounts and rule reasons are printed (spec FR-014).
"""

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from claims.adjudication_models import (
    AdjudicatedClaim,
    AdjudicationReport,
    AdjudicationTotals,
    SkippedClaim,
)


def build_adjudication_report(
    claims: list[AdjudicatedClaim],
    skipped: list[SkippedClaim],
    *,
    claims_folder: str,
    remittances_folder: str | None = None,
    now: Callable[[], datetime] = datetime.now,
) -> AdjudicationReport:
    """Count outcomes, total plan paid per currency (pay only) and Groq usage."""
    outcomes = [item.result.outcome for item in claims]
    paid: dict[str, Decimal] = {}
    for item in claims:
        if item.result.outcome == "pay":
            currency = item.claim.currency or "unknown"
            amount = Decimal(str(item.claim.totals.total_plan_paid or 0))
            paid[currency] = paid.get(currency, Decimal("0")) + amount
    groq_calls = sum(1 for item in claims if item.result.medical_review.method == "groq")
    payments = [item.result.payment for item in claims if item.result.payment]
    return AdjudicationReport(
        generated_at=now().isoformat(timespec="seconds"),
        claims_folder=claims_folder,
        totals=AdjudicationTotals(
            claims=len(claims),
            pay=outcomes.count("pay"),
            pend=outcomes.count("pend"),
            reject=outcomes.count("reject"),
            skipped=len(skipped),
        ),
        plan_paid_by_currency={cur: float(total) for cur, total in sorted(paid.items())},
        groq_api_used=groq_calls > 0,
        groq_calls=groq_calls,
        payments_instructed=sum(1 for p in payments if p.status == "instructed"),
        payments_no_payment_due=sum(1 for p in payments if p.status == "no_payment_due"),
        remittances_folder=remittances_folder,
        claims=claims,
        skipped=skipped,
    )


def save_adjudication_report(
    report: AdjudicationReport,
    reports_folder: Path,
    now: Callable[[], datetime] = datetime.now,
) -> Path:
    """Write the report to a new file; a clash adds -1, -2 and so on to the name."""
    reports_folder.mkdir(parents=True, exist_ok=True)
    stamp = now().strftime("%Y%m%d-%H%M%S")
    text = report.model_dump_json(indent=2)
    counter = 0
    while True:
        suffix = f"-{counter}" if counter else ""
        path = reports_folder / f"adjudication-report-{stamp}{suffix}.json"
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(text)
            return path
        except FileExistsError:
            counter += 1


def format_money(amounts: dict[str, float]) -> str:
    """`INR 495.00, USD 100.50`, or `none`."""
    if not amounts:
        return "none"
    return ", ".join(f"{cur} {amount:.2f}" for cur, amount in amounts.items())


def adjudication_summary(report: AdjudicationReport, path: Path) -> str:
    """The console summary from contracts/cli.md."""
    totals = report.totals
    groq = f"yes ({report.groq_calls} of {totals.claims} claims)" if report.groq_api_used else "no"
    lines = [
        "Adjudication:",
        f"Total claims: {totals.claims}",
        f"Pay: {totals.pay}",
        f"Pend: {totals.pend}",
        f"Reject: {totals.reject}",
        f"Skipped: {totals.skipped}",
        f"Plan paid: {format_money(report.plan_paid_by_currency)}",
        f"Groq API used: {groq}",
    ]
    if report.payments_instructed or report.payments_no_payment_due:
        lines.append(
            f"Payments: {report.payments_instructed} instructed, "
            f"{report.payments_no_payment_due} no payment due"
        )
    pended = [item for item in report.claims if item.result.outcome == "pend"]
    if pended:
        lines.append("Pended claims:")
        for item in pended:
            lines.append(f"  {item.claim.claim_id}: {'; '.join(item.result.pend_reasons)}")
    if report.skipped:
        lines.append("Skipped claims:")
        for skip in report.skipped:
            lines.append(f"  {skip.source_file}: {skip.reason}")
    if report.remittances_folder and (report.totals.pay or report.totals.reject):
        lines.append(f"Remittances: {report.remittances_folder}")
    lines.append(f"Adjudication report saved: {path}")
    return "\n".join(lines)
