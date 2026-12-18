"""The adjudication database (claims.db): outcomes, reviews, accumulators, payments, audit.

This is the only database the adjudication and payment agents write to; the reference
database stays read-only. Opened with `check_same_thread=False` because LangGraph may run
nodes on worker threads. All queries are parameterized.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from claims.adjudication_models import AdjudicatedClaim, PendingClaim

SCHEMA = """
CREATE TABLE IF NOT EXISTS "adjudications" (
    claim_id TEXT PRIMARY KEY,
    outcome TEXT NOT NULL CHECK (outcome IN ('pay', 'reject')),
    decided_by TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    currency TEXT,
    total_allowed REAL,
    total_plan_paid REAL,
    total_patient_responsibility REAL,
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS "adjudicationLines" (
    claim_id TEXT NOT NULL,
    line_number INTEGER NOT NULL,
    allowed_amount REAL,
    deductible_applied REAL,
    copay_applied REAL,
    plan_paid REAL,
    patient_responsibility REAL,
    reason_codes TEXT,
    PRIMARY KEY (claim_id, line_number)
);
CREATE TABLE IF NOT EXISTS "reviewTasks" (
    claim_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('open', 'resolved')),
    pend_reasons TEXT NOT NULL,
    proposed_plan_paid REAL,
    currency TEXT,
    opened_at TEXT NOT NULL,
    resolved_at TEXT,
    reviewer TEXT,
    decision TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS "accumulators" (
    policy_number TEXT NOT NULL,
    plan_year INTEGER NOT NULL,
    deductible_used REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (policy_number, plan_year)
);
CREATE TABLE IF NOT EXISTS "payments" (
    payment_id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL UNIQUE,
    payee_type TEXT NOT NULL CHECK (payee_type IN ('provider', 'member')),
    payee_id TEXT,
    amount REAL NOT NULL,
    currency TEXT,
    status TEXT NOT NULL CHECK (status IN ('instructed', 'no_payment_due')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS "remittances" (
    claim_id TEXT PRIMARY KEY,
    payment_id TEXT,
    file_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS "auditLog" (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    step TEXT NOT NULL,
    actor TEXT NOT NULL,
    at TEXT NOT NULL,
    detail TEXT
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect_claims_db(path: str | Path = ":memory:") -> sqlite3.Connection:
    """Open (and create if needed) the adjudication database."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def is_final(conn: sqlite3.Connection, claim_id: str) -> bool:
    """True when the claim already has a final outcome (pay or reject)."""
    row = conn.execute('SELECT 1 FROM "adjudications" WHERE claim_id = ?', (claim_id,))
    return row.fetchone() is not None


def record_final(conn: sqlite3.Connection, adjudicated: AdjudicatedClaim) -> None:
    """Store a final outcome, its line amounts, payment and remittance in one transaction.

    A pend is not final and is refused.
    """
    result, claim = adjudicated.result, adjudicated.claim
    if result.outcome not in ("pay", "reject"):
        raise ValueError("only final outcomes (pay or reject) can be recorded")
    totals = claim.totals
    with conn:
        conn.execute(
            'INSERT INTO "adjudications" VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (
                claim.claim_id,
                result.outcome,
                result.decided_by,
                result.decided_at,
                claim.currency,
                totals.total_allowed,
                totals.total_plan_paid,
                totals.total_patient_responsibility,
                adjudicated.model_dump_json(),
            ),
        )
        for line in claim.line_items:
            adj = line.adjudication
            if adj is None:
                continue
            conn.execute(
                'INSERT INTO "adjudicationLines" VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    claim.claim_id,
                    line.line_number,
                    adj.allowed_amount,
                    adj.deductible_applied,
                    adj.copay_applied,
                    adj.plan_paid,
                    adj.patient_responsibility,
                    ",".join(adj.adjustment_reason_codes),
                ),
            )
        payment = result.payment
        if payment is not None:
            conn.execute(
                'INSERT INTO "payments" VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    payment.payment_id,
                    payment.claim_id,
                    payment.payee_type,
                    payment.payee_id,
                    payment.amount,
                    payment.currency,
                    payment.status,
                    payment.created_at,
                ),
            )
        if result.remittance_file:
            conn.execute(
                'INSERT INTO "remittances" VALUES (?, ?, ?, ?)',
                (
                    claim.claim_id,
                    payment.payment_id if payment else None,
                    result.remittance_file,
                    _now(),
                ),
            )


def open_review(
    conn: sqlite3.Connection,
    claim_id: str,
    pend_reasons: list[str],
    proposed_plan_paid: float | None,
    currency: str | None,
) -> None:
    """Open (or reopen) the review task for a pended claim."""
    with conn:
        conn.execute(
            'INSERT OR REPLACE INTO "reviewTasks" '
            "(claim_id, status, pend_reasons, proposed_plan_paid, currency, opened_at) "
            "VALUES (?, 'open', ?, ?, ?, ?)",
            (claim_id, json.dumps(pend_reasons), proposed_plan_paid, currency, _now()),
        )


def has_open_review(conn: sqlite3.Connection, claim_id: str) -> bool:
    """True when the claim is waiting for a reviewer."""
    row = conn.execute(
        "SELECT 1 FROM \"reviewTasks\" WHERE claim_id = ? AND status = 'open'", (claim_id,)
    )
    return row.fetchone() is not None


def list_open_reviews(conn: sqlite3.Connection) -> list[PendingClaim]:
    """Return the open review tasks, oldest first."""
    rows = conn.execute(
        "SELECT claim_id, pend_reasons, proposed_plan_paid, currency, opened_at "
        "FROM \"reviewTasks\" WHERE status = 'open' ORDER BY opened_at, claim_id"
    ).fetchall()
    return [
        PendingClaim(
            claim_id=row[0],
            pend_reasons=json.loads(row[1]),
            proposed_plan_paid=row[2],
            currency=row[3],
            opened_at=row[4],
        )
        for row in rows
    ]


def resolve_review(
    conn: sqlite3.Connection, claim_id: str, decision: str, note: str | None, reviewer: str | None
) -> None:
    """Close the review task with the reviewer's decision."""
    with conn:
        conn.execute(
            "UPDATE \"reviewTasks\" SET status = 'resolved', resolved_at = ?, reviewer = ?, "
            "decision = ?, note = ? WHERE claim_id = ?",
            (_now(), reviewer, decision, note, claim_id),
        )


def deductible_used(conn: sqlite3.Connection, policy_number: str, plan_year: int) -> float:
    """Return the deductible already applied for the policy in the plan year."""
    row = conn.execute(
        'SELECT deductible_used FROM "accumulators" WHERE policy_number = ? AND plan_year = ?',
        (policy_number, plan_year),
    ).fetchone()
    return float(row[0]) if row else 0.0


def add_deductible(
    conn: sqlite3.Connection, policy_number: str, plan_year: int, amount: float
) -> None:
    """Add a final pay's applied deductible to the policy's accumulator."""
    with conn:
        conn.execute(
            'INSERT INTO "accumulators" (policy_number, plan_year, deductible_used) '
            "VALUES (?, ?, ?) ON CONFLICT (policy_number, plan_year) "
            "DO UPDATE SET deductible_used = deductible_used + excluded.deductible_used",
            (policy_number, plan_year, amount),
        )


def audit(conn: sqlite3.Connection, claim_id: str, step: str, actor: str, detail: str) -> None:
    """Append an audit entry (IDs and outcomes only, never member details)."""
    with conn:
        conn.execute(
            'INSERT INTO "auditLog" (claim_id, step, actor, at, detail) VALUES (?, ?, ?, ?, ?)',
            (claim_id, step, actor, _now(), detail),
        )
