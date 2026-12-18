"""Models for claim adjudication and payment (specs 003 and 004, see their data-model.md)."""

from typing import Literal

from pydantic import BaseModel, Field

from claims.models import ClaimRecord

Outcome = Literal["pay", "pend", "reject"]
Effect = Literal["deny_line", "pend", "reject_claim"]


class RuleCheck(BaseModel):
    """One entry in the rule trace."""

    rule: str
    line: int | None = None
    result: Literal["pass", "fail"]
    effect: Effect | None = None
    reason_code: str | None = None
    detail: str | None = None


class MedicalReviewRequest(BaseModel):
    """What the medical reviewer sees: codes and descriptions only, no patient details."""

    procedure_code: str
    procedure_description: str | None = None
    diagnoses: list[str] = Field(default_factory=list)


class MedicalReviewAnswer(BaseModel):
    """The medical reviewer's structured answer."""

    consistent: bool = Field(description="True if the procedure is clinically consistent.")
    concerns: list[str] = Field(default_factory=list, description="Short reasons for doubt.")
    confidence: float = Field(description="Confidence from 0.0 to 1.0.")


class MedicalReview(BaseModel):
    """Medical review outcome for one claim."""

    method: Literal["rules", "groq", "human"] = "rules"
    consistent: bool | None = None
    concerns: list[str] = Field(default_factory=list)
    confidence: float | None = None


class PaymentRecord(BaseModel):
    """A payment instruction (spec 004). Never sent to a real payment system."""

    payment_id: str
    claim_id: str
    payee_type: Literal["provider", "member"]
    payee_id: str | None = None
    amount: float
    currency: str | None = None
    status: Literal["instructed", "no_payment_due"]
    created_at: str


class AdjudicationResult(BaseModel):
    """The decision for one claim and how it was reached."""

    outcome: Outcome
    decided_by: Literal["auto", "reviewer"] = "auto"
    decided_at: str
    reasons: list[str] = Field(default_factory=list)
    pend_reasons: list[str] = Field(default_factory=list)
    rule_trace: list[RuleCheck] = Field(default_factory=list)
    medical_review: MedicalReview = Field(default_factory=MedicalReview)
    reviewer: str | None = None
    reviewer_note: str | None = None
    payment: PaymentRecord | None = None
    remittance_file: str | None = None


class AdjudicatedClaim(BaseModel):
    """A claim with its line adjudication, totals and status filled, plus the result."""

    claim: ClaimRecord
    result: AdjudicationResult


class PendingClaim(BaseModel):
    """One open review task, for the `pending` listing."""

    claim_id: str
    pend_reasons: list[str] = Field(default_factory=list)
    proposed_plan_paid: float | None = None
    currency: str | None = None
    opened_at: str | None = None


class SkippedClaim(BaseModel):
    """A claim that was not adjudicated in this run, and why."""

    source_file: str
    claim_id: str | None = None
    reason: Literal["failed validation", "already adjudicated", "already pending"]


class AdjudicationTotals(BaseModel):
    claims: int = 0
    pay: int = 0
    pend: int = 0
    reject: int = 0
    skipped: int = 0


class AdjudicationReport(BaseModel):
    """The JSON report for one adjudication run."""

    generated_at: str
    claims_folder: str
    totals: AdjudicationTotals
    plan_paid_by_currency: dict[str, float] = Field(default_factory=dict)
    groq_api_used: bool = False
    groq_calls: int = 0
    payments_instructed: int = 0
    payments_no_payment_due: int = 0
    remittances_folder: str | None = None
    claims: list[AdjudicatedClaim] = Field(default_factory=list)
    skipped: list[SkippedClaim] = Field(default_factory=list)
