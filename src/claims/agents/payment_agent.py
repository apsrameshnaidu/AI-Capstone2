"""Payment Agent: settlement instructions and remittance advice (spec 004).

Payment records are instructions only: nothing here connects to a payment system (FR-006).
The remittance is a simplified JSON summary, not an X12 835 or any other standard (FR-009).
"""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from claims import adjudication_ref as ref
from claims.adjudication_models import AdjudicatedClaim, PaymentRecord

DOCUMENT_LABEL = "remittance advice (simplified, not X12 835)"
PAYEE_BY_MODE = {"cashless": "provider", "reimbursement": "member"}


class PayeeRequired(Exception):
    """Raised when a paid claim has no known settlement mode and no reviewer payee."""


def settle(
    adjudicated: AdjudicatedClaim,
    settlement_mode: str | None,
    payee_override: str | None = None,
    now: Callable[[], datetime] = datetime.now,
) -> PaymentRecord | None:
    """Return the payment instruction for a paid claim, or None for a reject (FR-002, 003)."""
    if adjudicated.result.outcome != "pay":
        return None
    payee_type = payee_override or PAYEE_BY_MODE.get(settlement_mode or "")
    if payee_type not in ("provider", "member"):
        raise PayeeRequired(
            f"settlement mode unknown for {adjudicated.claim.claim_id}; "
            "resume with --payee provider or --payee member"
        )
    claim = adjudicated.claim
    if payee_type == "provider":
        provider = claim.provider
        payee_id = (provider.provider_id or provider.npi_or_reg_id) if provider else None
    else:
        payee_id = claim.patient.patient_id if claim.patient else None
    amount = round(claim.totals.total_plan_paid or 0.0, 2)
    return PaymentRecord(
        payment_id=f"PAY-{claim.claim_id}",
        claim_id=claim.claim_id or "",
        payee_type=payee_type,
        payee_id=payee_id,
        amount=amount,
        currency=claim.currency,
        status="instructed" if amount > 0 else "no_payment_due",
        created_at=now().isoformat(timespec="seconds"),
    )


def _reason_codes(conn: sqlite3.Connection, codes: list[str]) -> list[dict[str, str]]:
    return [
        {"code": code, "description": ref.reason_description(conn, code) or "unknown reason code"}
        for code in codes
    ]


def build_remittance(adjudicated: AdjudicatedClaim, ref_conn: sqlite3.Connection) -> dict:
    """Return the remittance advice for a final claim (FR-004)."""
    claim, result = adjudicated.claim, adjudicated.result
    payment = result.payment
    lines: list[dict[str, Any]] = []
    for item in sorted(claim.line_items, key=lambda line: line.line_number):
        adj = item.adjudication
        if adj is None:
            continue
        lines.append(
            {
                "line_number": item.line_number,
                "service_code": item.service_code,
                "billed": item.total_charge,
                "allowed": adj.allowed_amount,
                "deductible_applied": adj.deductible_applied,
                "copay_applied": adj.copay_applied,
                "plan_paid": adj.plan_paid,
                "patient_responsibility": adj.patient_responsibility,
                "reason_codes": _reason_codes(ref_conn, adj.adjustment_reason_codes),
            }
        )
    return {
        "document": DOCUMENT_LABEL,
        "claim_id": claim.claim_id,
        "outcome": result.outcome,
        "decided_by": result.decided_by,
        "payee_type": payment.payee_type if payment else None,
        "payee_id": payment.payee_id if payment else None,
        "payment_id": payment.payment_id if payment else None,
        "currency": claim.currency,
        "lines": lines,
        "totals": claim.totals.model_dump(),
    }


def save_remittance(remittance: dict, folder: Path) -> Path:
    """Write `remittance-<claim_id>.json`; a clash adds -1, -2 and so on (FR-005)."""
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(remittance, indent=2)
    counter = 0
    while True:
        suffix = f"-{counter}" if counter else ""
        path = folder / f"remittance-{remittance['claim_id']}{suffix}.json"
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(text)
            return path
        except FileExistsError:
            counter += 1
