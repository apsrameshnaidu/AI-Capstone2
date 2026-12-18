"""Read-only lookups on the adjudication reference tables (spec 003 data-model.md).

All queries are parameterized. Column names are listed once, in ADJUDICATION_COLUMNS.
"""

import sqlite3

from claims.reference_db import ReferenceDbError

ADJUDICATION_COLUMNS: dict[str, tuple[str, ...]] = {
    "diagnosisCodes": ("code", "description", "billable"),
    "procedureCodes": ("code_system", "code", "description", "category"),
    "diagnosisProcedureRules": ("service_code", "diagnosis_prefix"),
    "feeSchedule": ("code_system", "code", "currency", "allowed_amount"),
    "policyBenefits": (
        "plan_name",
        "category",
        "covered",
        "prior_auth_required",
        "oon_coverage_pct",
    ),
    "exclusions": ("plan_name", "code_prefix", "reason"),
    "adjustmentReasonCodes": ("code", "description"),
    "decisionRules": ("rule_id", "effect", "reason_code", "description"),
}

SEED_HINT = "run `python -m claims.seed_reference --force` to recreate it"


def check_adjudication_schema(conn: sqlite3.Connection) -> None:
    """Raise ReferenceDbError naming the first missing adjudication table or column."""
    for table, expected in ADJUDICATION_COLUMNS.items():
        present = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
        missing = [column for column in expected if column not in present]
        if not present or missing:
            name = table if not present else f"{table}.{missing[0]}"
            raise ReferenceDbError(
                f"reference database is missing adjudication table or column: {name}; {SEED_HINT}"
            )


def _one(conn: sqlite3.Connection, sql: str, params: tuple) -> sqlite3.Row | None:
    cursor = conn.execute(sql, params)
    cursor.row_factory = sqlite3.Row
    return cursor.fetchone()


def diagnosis(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    """Return the diagnosisCodes row for `code`, or None."""
    return _one(conn, 'SELECT * FROM "diagnosisCodes" WHERE code = ?', (code,))


def procedure(conn: sqlite3.Connection, code_system: str, code: str) -> sqlite3.Row | None:
    """Return the procedureCodes row, or None."""
    sql = 'SELECT * FROM "procedureCodes" WHERE code_system = ? AND code = ?'
    return _one(conn, sql, (code_system, code))


def consistency_prefixes(conn: sqlite3.Connection, service_code: str) -> list[str]:
    """Return the diagnosis prefixes that support `service_code` (empty: no rule)."""
    sql = 'SELECT diagnosis_prefix FROM "diagnosisProcedureRules" WHERE service_code = ?'
    return [row[0] for row in conn.execute(sql, (service_code,))]


def fee(conn: sqlite3.Connection, code_system: str, code: str, currency: str) -> float | None:
    """Return the fee schedule rate per unit, or None."""
    sql = (
        'SELECT allowed_amount FROM "feeSchedule" '
        "WHERE code_system = ? AND code = ? AND currency = ?"
    )
    row = conn.execute(sql, (code_system, code, currency)).fetchone()
    return float(row[0]) if row else None


def benefit(conn: sqlite3.Connection, plan_name: str, category: str) -> sqlite3.Row | None:
    """Return the policyBenefits row for the plan and service category, or None."""
    sql = 'SELECT * FROM "policyBenefits" WHERE plan_name = ? AND category = ?'
    return _one(conn, sql, (plan_name, category))


def exclusion(conn: sqlite3.Connection, plan_name: str, service_code: str) -> str | None:
    """Return the exclusion reason when a plan exclusion matches the service code."""
    sql = 'SELECT code_prefix, reason FROM "exclusions" WHERE plan_name = ?'
    for prefix, reason in conn.execute(sql, (plan_name,)):
        if service_code.startswith(prefix):
            return reason or "excluded by the plan"
    return None


def decision_rule(conn: sqlite3.Connection, rule_id: str) -> tuple[str, str | None]:
    """Return (effect, reason_code) for a rule. A missing rule is a setup error."""
    row = conn.execute(
        'SELECT effect, reason_code FROM "decisionRules" WHERE rule_id = ?', (rule_id,)
    ).fetchone()
    if row is None:
        raise ReferenceDbError(f"decisionRules has no row for rule {rule_id}; {SEED_HINT}")
    return row[0], row[1]


def reason_description(conn: sqlite3.Connection, code: str) -> str | None:
    """Return the description of an adjustment reason code, or None."""
    row = conn.execute(
        'SELECT description FROM "adjustmentReasonCodes" WHERE code = ?', (code,)
    ).fetchone()
    return row[0] if row else None
