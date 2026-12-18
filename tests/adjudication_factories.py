"""Shared synthetic data for adjudication tests: seeded databases and claim builders."""

import sqlite3

from claims.adjudication_db import connect_claims_db
from claims.models import (
    ClaimRecord,
    Diagnosis,
    IntakeInfo,
    LineItem,
    Patient,
    Policy,
    Provider,
    Totals,
)
from claims.seed_reference import create_schema, seed_adjudication_data, seed_demo_data

DIAGNOSES = {"J06.9": "Acute upper respiratory infection", "R50.9": "Fever", "J06": "Header"}


def reference_db() -> sqlite3.Connection:
    """An in-memory reference database with the demo and adjudication rows."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    create_schema(conn)
    seed_demo_data(conn)
    seed_adjudication_data(conn)
    return conn


def claims_db() -> sqlite3.Connection:
    return connect_claims_db(":memory:")


def make_claim(
    lines: list[tuple[str, float, list[int]]] | None = None,
    *,
    claim_id: str = "CLM-T-1",
    policy_number: str = "POL-IND-000001",
    patient_id: str = "PAT-10492",
    in_network: bool = True,
    diagnoses: list[str] | None = None,
    currency: str = "INR",
) -> ClaimRecord:
    """A validated claim. `lines` are (service_code, total_charge, diagnosis_pointers)."""
    lines = lines if lines is not None else [("99213", 1200.0, [1, 2]), ("87880", 950.0, [1])]
    codes = diagnoses if diagnoses is not None else ["J06.9", "R50.9"]
    items = [
        LineItem(
            line_number=n,
            service_code_system="CPT",
            service_code=code,
            quantity=1,
            unit_charge=charge,
            total_charge=charge,
            diagnosis_pointers=pointers,
        )
        for n, (code, charge, pointers) in enumerate(lines, start=1)
    ]
    return ClaimRecord(
        intake=IntakeInfo(source_file=f"{claim_id}.md", status="valid", read_method="json"),
        claim_id=claim_id,
        claim_type="outpatient",
        service_date_start="2026-11-15",
        currency=currency,
        patient=Patient(
            patient_id=patient_id,
            name="Synthetic Patient",
            date_of_birth="1992-04-22",
            policy=Policy(policy_number=policy_number),
        ),
        provider=Provider(provider_id="PRV-5555", in_network=in_network),
        diagnoses=[
            Diagnosis(sequence=i, code_system="ICD-10", code=c, description=DIAGNOSES.get(c))
            for i, c in enumerate(codes, start=1)
        ],
        line_items=items,
        totals=Totals(total_billed=sum(charge for _, charge, _ in lines)),
    )
