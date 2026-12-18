"""Create the reference tables and insert synthetic demo rows.

Usage: `python -m claims.seed_reference [path] [--force]`. The path defaults to the
`reference-db` setting. An existing database file is never overwritten without --force.
All rows are made-up data.
"""

import argparse
import sqlite3
import sys
from pathlib import Path

from claims import sample_reference_data as dataset
from claims.config import load_reference_db

SCHEMA = """
CREATE TABLE "patientDetails" (
    patient_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    date_of_birth TEXT,
    gender TEXT
);
CREATE TABLE "providerDetails" (
    provider_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    npi_or_reg_id TEXT,
    specialty TEXT,
    in_network INTEGER,
    street TEXT,
    city TEXT,
    state TEXT,
    postal_code TEXT,
    country TEXT
);
CREATE INDEX idx_provider_npi ON "providerDetails" (npi_or_reg_id);
CREATE TABLE "policyDetails" (
    policy_number TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL,
    plan_name TEXT,
    insurer_name TEXT,
    settlement_mode TEXT,
    deductible_remaining REAL,
    copay_percentage REAL,
    coverage_start TEXT,
    coverage_end TEXT
);
"""

# Adjudication reference tables (spec 003 data-model.md). All rows are made-up demo data;
# reason codes and descriptions are illustrative, not an official code list.
ADJUDICATION_SCHEMA = """
CREATE TABLE "diagnosisCodes" (
    code TEXT PRIMARY KEY,
    description TEXT,
    billable INTEGER NOT NULL
);
CREATE TABLE "procedureCodes" (
    code_system TEXT NOT NULL,
    code TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL,
    PRIMARY KEY (code_system, code)
);
CREATE TABLE "diagnosisProcedureRules" (
    service_code TEXT NOT NULL,
    diagnosis_prefix TEXT NOT NULL
);
CREATE TABLE "feeSchedule" (
    code_system TEXT NOT NULL,
    code TEXT NOT NULL,
    currency TEXT NOT NULL,
    allowed_amount REAL NOT NULL,
    PRIMARY KEY (code_system, code, currency)
);
CREATE TABLE "policyBenefits" (
    plan_name TEXT NOT NULL,
    category TEXT NOT NULL,
    covered INTEGER NOT NULL,
    prior_auth_required INTEGER NOT NULL,
    oon_coverage_pct REAL NOT NULL,
    PRIMARY KEY (plan_name, category)
);
CREATE TABLE "exclusions" (
    plan_name TEXT NOT NULL,
    code_prefix TEXT NOT NULL,
    reason TEXT
);
CREATE TABLE "adjustmentReasonCodes" (
    code TEXT PRIMARY KEY,
    description TEXT NOT NULL
);
CREATE TABLE "decisionRules" (
    rule_id TEXT PRIMARY KEY,
    effect TEXT NOT NULL CHECK (effect IN ('deny_line', 'pend', 'reject_claim')),
    reason_code TEXT,
    description TEXT
);
"""

DIAGNOSIS_CODES = [
    ("J06.9", "Acute upper respiratory infection, unspecified", 1),
    ("J06", "Acute upper respiratory infections (category header)", 0),
    ("R50.9", "Fever, unspecified", 1),
    ("R05.9", "Cough, unspecified", 1),
    ("R07.9", "Chest pain, unspecified", 1),
    ("I10", "Essential (primary) hypertension", 1),
    ("E11.9", "Type 2 diabetes mellitus without complications", 1),
    ("M17.11", "Unilateral primary osteoarthritis, right knee", 1),
]

PROCEDURE_CODES = [
    ("CPT", "99213", "Office outpatient visit, established patient", "office_visit"),
    ("CPT", "87880", "Infectious agent antigen detection; Streptococcus, group A", "lab"),
    ("CPT", "93000", "Electrocardiogram, routine, with interpretation", "diagnostic"),
    ("CPT", "71046", "Radiologic examination, chest; 2 views", "imaging"),
    ("CPT", "27447", "Arthroplasty, knee, total", "surgery"),
    ("CPT", "15780", "Dermabrasion; total face", "surgery"),
]

DIAGNOSIS_PROCEDURE_RULES = [
    ("87880", "J0"),
    ("87880", "R50"),
    ("93000", "I"),
    ("93000", "R07"),
    ("71046", "J"),
    ("71046", "R05"),
    ("71046", "R50"),
    ("27447", "M17"),
]

FEE_SCHEDULE = [
    ("CPT", "99213", "INR", 1100.0),
    ("CPT", "87880", "INR", 950.0),
    ("CPT", "93000", "INR", 600.0),
    ("CPT", "71046", "INR", 1800.0),
    ("CPT", "27447", "INR", 250000.0),
    ("CPT", "15780", "INR", 40000.0),
    ("CPT", "99213", "USD", 120.0),
    ("CPT", "87880", "USD", 40.0),
    ("CPT", "93000", "USD", 60.0),
]

POLICY_BENEFITS = [
    ("Comprehensive Care Plus", "office_visit", 1, 0, 60.0),
    ("Comprehensive Care Plus", "lab", 1, 0, 60.0),
    ("Comprehensive Care Plus", "diagnostic", 1, 0, 60.0),
    ("Comprehensive Care Plus", "imaging", 1, 1, 60.0),
    ("Comprehensive Care Plus", "surgery", 1, 1, 0.0),
    ("Basic Shield", "office_visit", 1, 0, 0.0),
    ("Basic Shield", "lab", 1, 0, 0.0),
    ("Basic Shield", "diagnostic", 0, 0, 0.0),
    ("Basic Shield", "imaging", 0, 0, 0.0),
    ("Family Plus", "office_visit", 1, 0, 50.0),
    ("Family Plus", "lab", 1, 0, 50.0),
    ("Family Plus", "diagnostic", 1, 0, 50.0),
    ("Family Plus", "imaging", 1, 0, 50.0),
]

EXCLUSIONS = [
    ("Comprehensive Care Plus", "157", "Cosmetic procedures are excluded"),
]

ADJUSTMENT_REASON_CODES = [
    ("CO-11", "Diagnosis is inconsistent with the procedure"),
    ("CO-16", "Claim lacks information or has errors"),
    ("CO-45", "Charge exceeds the fee schedule or maximum allowable amount"),
    ("CO-50", "Not deemed a medical necessity"),
    ("CO-96", "Non-covered charge"),
    ("CO-197", "Prior authorization absent"),
    ("CO-204", "Service not covered under the current benefit plan"),
    ("PR-1", "Deductible amount"),
    ("PR-2", "Coinsurance amount"),
]

DECISION_RULES = [
    ("DX_VALID", "deny_line", "CO-16", "Diagnosis code unknown or not billable"),
    ("EXCLUDED", "deny_line", "CO-96", "Service excluded by the plan"),
    ("BENEFIT_FOUND", "pend", "CO-16", "No benefit rule for the plan and service"),
    ("COVERED", "deny_line", "CO-204", "Service not covered by the plan"),
    ("OON_COVERED", "deny_line", "CO-204", "No out-of-network coverage"),
    ("PRIOR_AUTH", "pend", "CO-197", "Prior authorization required"),
    ("FEE_FOUND", "pend", "CO-16", "No fee schedule rate"),
    ("DX_PROCEDURE_MATCH", "pend", "CO-11", "Procedure not supported by the diagnoses"),
    ("AMOUNT_LIMIT", "pend", "CO-50", "Amount over review limit"),
    ("SETTLEMENT_MODE", "pend", "CO-16", "Settlement mode unknown"),
]


PATIENTS = [
    ("PAT-10492", "Ananya Rao", "1992-04-22", "F"),
    ("PAT-20001", "Rahul Mehta", "1985-09-10", "M"),
    ("PAT-30002", "Sara Khan", "1978-01-30", "F"),
]

PROVIDERS = [
    (
        "PRV-5555",
        "Apex Diagnostic & Specialty Clinic",
        "REG-TS-55412",
        "Internal Medicine",
        1,
        "14 Jubilee Hills Road",
        "Hyderabad",
        "Telangana",
        "500033",
        "IN",
    ),
    (
        "PRV-6666",
        "Lakeview Family Care",
        "REG-KA-77120",
        "General Practice",
        0,
        "22 Lake Road",
        "Bengaluru",
        "Karnataka",
        "560001",
        "IN",
    ),
    (
        "PRV-7777",
        "City Heart Institute",
        "1003000126",
        "Cardiology",
        1,
        "500 Main Street",
        "Springfield",
        "Illinois",
        "62701",
        "US",
    ),
]

POLICIES = [
    (
        "POL-IND-000001",
        "PAT-10492",
        "Comprehensive Care Plus",
        "StarShield Health",
        "reimbursement",
        1500.0,
        10.0,
        "2026-01-01",
        "2026-12-31",
    ),
    (
        "POL-IND-000002",
        "PAT-20001",
        "Basic Shield",
        "StarShield Health",
        "cashless",
        5000.0,
        20.0,
        "2025-01-01",
        "2026-06-30",
    ),
    (
        "POL-IND-000003",
        "PAT-30002",
        "Family Plus",
        "StarShield Health",
        "reimbursement",
        0.0,
        0.0,
        "2026-01-01",
        None,
    ),
]


# Rows that match the sample claim in documents/claims_intake/claims.md (the positive scenario).
# Kept apart from seed_demo_data so the unit tests keep a small, fixed dataset.
SAMPLE_PROVIDERS = [
    (
        "PRV-3091",
        "Apex Diagnostic & Specialty Clinic",
        "REG-TS-55412",
        "Internal Medicine",
        1,
        "14 Jubilee Hills Road",
        "Hyderabad",
        "Telangana",
        "500033",
        "IN",
    ),
]

SAMPLE_POLICIES = [
    (
        "POL-IND-773910",
        "PAT-10492",
        "Comprehensive Care Plus",
        "StarShield Health",
        "reimbursement",
        1500.0,
        10.0,
        "2026-01-01",
        "2026-12-31",
    ),
]


def create_schema(conn: sqlite3.Connection) -> None:
    """Create the validation and adjudication reference tables."""
    conn.executescript(SCHEMA)
    conn.executescript(ADJUDICATION_SCHEMA)


def seed_adjudication_data(conn: sqlite3.Connection) -> None:
    """Insert the synthetic adjudication reference rows (spec 003)."""
    rows = {
        "diagnosisCodes": DIAGNOSIS_CODES,
        "procedureCodes": PROCEDURE_CODES,
        "diagnosisProcedureRules": DIAGNOSIS_PROCEDURE_RULES,
        "feeSchedule": FEE_SCHEDULE,
        "policyBenefits": POLICY_BENEFITS,
        "exclusions": EXCLUSIONS,
        "adjustmentReasonCodes": ADJUSTMENT_REASON_CODES,
        "decisionRules": DECISION_RULES,
    }
    for table, values in rows.items():
        marks = ", ".join("?" * len(values[0]))
        conn.executemany(f'INSERT INTO "{table}" VALUES ({marks})', values)
    conn.commit()


def seed_demo_data(conn: sqlite3.Connection) -> None:
    """Insert the synthetic demo rows."""
    conn.executemany('INSERT INTO "patientDetails" VALUES (?, ?, ?, ?)', PATIENTS)
    conn.executemany('INSERT INTO "providerDetails" VALUES (?,?,?,?,?,?,?,?,?,?)', PROVIDERS)
    conn.executemany('INSERT INTO "policyDetails" VALUES (?,?,?,?,?,?,?,?,?)', POLICIES)
    conn.commit()


def seed_sample_claim_data(conn: sqlite3.Connection) -> None:
    """Insert the rows that the sample claims in documents/claims_intake are checked against."""
    conn.executemany('INSERT INTO "providerDetails" VALUES (?,?,?,?,?,?,?,?,?,?)', SAMPLE_PROVIDERS)
    conn.executemany('INSERT INTO "policyDetails" VALUES (?,?,?,?,?,?,?,?,?)', SAMPLE_POLICIES)
    conn.commit()


def seed_claims_dataset(conn: sqlite3.Connection) -> None:
    """Insert the rows for the 100-claim sample dataset (assets/claims.json).

    80 of those claims match these rows; 20 are made not to match on purpose
    (see sample_reference_data.INVALID_CLAIMS). Requires the demo and adjudication rows first.
    """
    rows = {
        "patientDetails": dataset.DATASET_PATIENTS,
        "providerDetails": dataset.DATASET_PROVIDERS,
        "policyDetails": dataset.DATASET_POLICIES,
        "diagnosisCodes": dataset.DATASET_DIAGNOSIS_CODES,
        "procedureCodes": dataset.DATASET_PROCEDURE_CODES,
        "diagnosisProcedureRules": dataset.DATASET_DIAGNOSIS_PROCEDURE_RULES,
        "feeSchedule": dataset.DATASET_FEE_SCHEDULE,
        "policyBenefits": dataset.DATASET_POLICY_BENEFITS,
    }
    for table, values in rows.items():
        marks = ", ".join("?" * len(values[0]))
        conn.executemany(f'INSERT INTO "{table}" VALUES ({marks})', values)
    conn.commit()


def main(argv: list[str] | None = None) -> int:
    """Create a demo database file. Returns the exit code."""
    parser = argparse.ArgumentParser(description="Create the synthetic reference database.")
    parser.add_argument("path", nargs="?", help="database file (default: reference-db setting)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing file")
    args = parser.parse_args(argv)
    path = Path(args.path) if args.path else load_reference_db()

    if path.exists() and not args.force:
        print(f"Error: {path} already exists (use --force to overwrite)", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        create_schema(conn)
        seed_demo_data(conn)
        seed_sample_claim_data(conn)
        seed_adjudication_data(conn)
        seed_claims_dataset(conn)
    finally:
        conn.close()
    print(f"Created reference database: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
