"""Data models shared by the claim intake agents."""

from typing import Literal

from pydantic import BaseModel, Field


class ClaimExtraction(BaseModel):
    """Raw claim fields extracted from one Markdown claim document.

    Every field is optional because the document may be incomplete. Values are kept
    as written; validation normalizes and checks them afterwards.
    """

    claim_id: str | None = Field(default=None, description="Claim ID or claim number.")
    member_id: str | None = Field(default=None, description="Member or subscriber ID.")
    member_name: str | None = Field(default=None, description="Member full name.")
    member_dob: str | None = Field(default=None, description="Member date of birth as written.")
    provider_name: str | None = Field(default=None, description="Provider or facility name.")
    provider_npi: str | None = Field(default=None, description="Provider NPI number.")
    date_of_service: str | None = Field(default=None, description="Date of service as written.")
    diagnosis_codes: list[str] = Field(
        default_factory=list, description="Diagnosis codes (for example ICD-10 codes)."
    )
    procedure_codes: list[str] = Field(
        default_factory=list, description="Procedure codes (for example CPT or HCPCS codes)."
    )
    billed_amount: str | None = Field(
        default=None, description="Total billed amount as written, for example '$1,250.00'."
    )


class ClaimRecord(BaseModel):
    """One validated claim produced by the Intake Agent."""

    source_file: str
    claim_id: str | None = None
    member_id: str | None = None
    member_name: str | None = None
    member_dob: str | None = None
    provider_name: str | None = None
    provider_npi: str | None = None
    date_of_service: str | None = None
    diagnosis_codes: list[str] = Field(default_factory=list)
    procedure_codes: list[str] = Field(default_factory=list)
    billed_amount: float | None = None
    status: Literal["valid", "invalid"]
    problems: list[str] = Field(default_factory=list)


class IntakeResponse(BaseModel):
    """What the Intake Agent hands to the Output Agent."""

    folder: str
    claims: list[ClaimRecord] = Field(default_factory=list)
    files_read: int = 0
    valid_count: int = 0
    invalid_count: int = 0
