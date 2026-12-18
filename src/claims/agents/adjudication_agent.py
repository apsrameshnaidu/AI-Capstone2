"""Adjudication Agent: rule checks, medical review, pricing and the pay/pend/reject decision.

Plain Python (spec 003). The AI model is reached only through the optional `reviewer`
function for borderline diagnosis and procedure pairs, and it can only pend a claim
(FR-008). Rule effects come from the `decisionRules` table (FR-003). Claim contents are
never logged.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from claims import adjudication_db as cdb
from claims import adjudication_ref as ref
from claims.adjudication_models import (
    AdjudicatedClaim,
    AdjudicationResult,
    MedicalReview,
    MedicalReviewAnswer,
    MedicalReviewRequest,
    Outcome,
    RuleCheck,
)
from claims.models import Adjudication, ClaimRecord, Diagnosis, LineItem
from claims.pricing import LineInput, price_lines
from claims.reference_db import find_policy

MedicalReviewer = Callable[[MedicalReviewRequest], MedicalReviewAnswer]

AMOUNT_LIMIT = 50000.0
CONFIDENCE_CUTOFF = 0.8
SETTLEMENT_MODES = ("cashless", "reimbursement")
STATUS_BY_OUTCOME = {"pay": "approved", "pend": "pended", "reject": "denied"}


@dataclass(frozen=True)
class ClaimContext:
    """Policy facts used by the rules and pricing, taken from the reference tables."""

    policy_number: str | None
    plan_name: str | None
    settlement_mode: str | None
    copay_pct: float
    deductible_start: float
    plan_year: int
    in_network: bool
    currency: str | None


def _plan_year(claim: ClaimRecord) -> int:
    try:
        return date.fromisoformat(claim.service_date_start or "").year
    except ValueError:
        return date.today().year


def claim_context(claim: ClaimRecord, ref_conn, claims_conn) -> ClaimContext:
    """Collect the policy values from policyDetails and the deductible still available."""
    policy = claim.patient.policy if claim.patient else None
    number = policy.policy_number if policy else None
    rows = find_policy(ref_conn, number) if number else []
    row = rows[0] if len(rows) == 1 else None
    year = _plan_year(claim)
    remaining = float(row["deductible_remaining"] or 0) if row else 0.0
    used = cdb.deductible_used(claims_conn, number, year) if number else 0.0
    in_network = claim.provider.in_network if claim.provider else None
    return ClaimContext(
        policy_number=number,
        plan_name=row["plan_name"] if row else None,
        settlement_mode=row["settlement_mode"] if row else None,
        copay_pct=float(row["copay_percentage"] or 0) if row else 0.0,
        deductible_start=max(remaining - used, 0.0),
        plan_year=year,
        in_network=in_network is not False,
        currency=claim.currency,
    )


def _check(ref_conn, rule: str, line: int | None, passed: bool, detail: str) -> RuleCheck:
    if passed:
        return RuleCheck(rule=rule, line=line, result="pass")
    effect, code = ref.decision_rule(ref_conn, rule)
    return RuleCheck(
        rule=rule, line=line, result="fail", effect=effect, reason_code=code, detail=detail
    )


def _line_diagnoses(claim: ClaimRecord, item: LineItem) -> list[Diagnosis]:
    if not item.diagnosis_pointers:
        return list(claim.diagnoses)
    wanted = set(item.diagnosis_pointers)
    return [d for d in claim.diagnoses if d.sequence in wanted]


def _line_rules(
    claim: ClaimRecord, item: LineItem, ctx: ClaimContext, ref_conn
) -> tuple[list[RuleCheck], MedicalReviewRequest | None]:
    """Run the line rules in data-model.md order; stop at the first deny."""
    n, code = item.line_number, item.service_code or ""
    checks: list[RuleCheck] = []

    def add(rule: str, passed: bool, detail: str) -> bool:
        checks.append(_check(ref_conn, rule, n, passed, detail))
        return checks[-1].result == "fail" and checks[-1].effect == "deny_line"

    diagnoses = _line_diagnoses(claim, item)
    bad = [d.code or "?" for d in diagnoses if not _billable(ref_conn, d.code)]
    if add("DX_VALID", not bad and bool(diagnoses), f"diagnosis {', '.join(bad) or 'missing'}"):
        return checks, None
    reason = ref.exclusion(ref_conn, ctx.plan_name or "", code)
    if add("EXCLUDED", reason is None, reason or ""):
        return checks, None
    proc = ref.procedure(ref_conn, item.service_code_system or "", code)
    benefit = ref.benefit(ref_conn, ctx.plan_name or "", proc["category"]) if proc else None
    if add("BENEFIT_FOUND", benefit is not None, "no benefit rule for plan"):
        return checks, None
    if benefit is not None:
        if add("COVERED", bool(benefit["covered"]), "service not covered"):
            return checks, None
        oon_ok = ctx.in_network or float(benefit["oon_coverage_pct"]) > 0
        if add("OON_COVERED", oon_ok, "no out-of-network coverage"):
            return checks, None
        add("PRIOR_AUTH", not benefit["prior_auth_required"], "prior authorization required")
    rate = ref.fee(ref_conn, item.service_code_system or "", code, ctx.currency or "")
    add("FEE_FOUND", rate is not None, "no fee schedule rate")
    prefixes = ref.consistency_prefixes(ref_conn, code)
    matched = not prefixes or any((d.code or "").startswith(p) for d in diagnoses for p in prefixes)
    if matched:
        checks.append(RuleCheck(rule="DX_PROCEDURE_MATCH", line=n, result="pass"))
        return checks, None
    request = MedicalReviewRequest(
        procedure_code=code,
        procedure_description=proc["description"] if proc else item.description,
        diagnoses=[f"{d.code} {d.description or ''}".strip() for d in diagnoses],
    )
    return checks, request


def _billable(ref_conn, code: str | None) -> bool:
    row = ref.diagnosis(ref_conn, code) if code else None
    return bool(row and row["billable"])


def run_medical_review(
    ref_conn,
    requests: dict[int, MedicalReviewRequest],
    reviewer: MedicalReviewer | None,
) -> tuple[MedicalReview, list[RuleCheck]]:
    """Ask the reviewer about borderline lines; only a confident 'consistent' clears them."""
    if not requests:
        return MedicalReview(method="rules"), []
    checks: list[RuleCheck] = []
    if reviewer is None:
        for line in requests:
            checks.append(
                _check(ref_conn, "DX_PROCEDURE_MATCH", line, False, "medical review needs a person")
            )
        return MedicalReview(method="human"), checks
    review = MedicalReview(method="groq", consistent=True, confidence=1.0)
    for line, request in requests.items():
        try:
            answer = reviewer(request)
        except Exception as exc:  # a failed call pends the claim and still counts as used
            answer = MedicalReviewAnswer(
                consistent=False,
                concerns=[f"medical review failed: {type(exc).__name__}"],
                confidence=0.0,
            )
        cleared = answer.consistent and answer.confidence >= CONFIDENCE_CUTOFF
        review.consistent = bool(review.consistent and answer.consistent)
        review.confidence = min(review.confidence or 1.0, answer.confidence)
        review.concerns.extend(answer.concerns)
        detail = "; ".join(answer.concerns) or f"model confidence {answer.confidence:.2f}"
        checks.append(_check(ref_conn, "DX_PROCEDURE_MATCH", line, cleared, detail))
    return review, checks


def evaluate_rules(
    claim: ClaimRecord, ctx: ClaimContext, ref_conn, reviewer: MedicalReviewer | None = None
) -> tuple[list[RuleCheck], MedicalReview]:
    """Return the full rule trace and the medical review for a claim (spec FR-002, FR-008)."""
    checks: list[RuleCheck] = []
    requests: dict[int, MedicalReviewRequest] = {}
    for item in sorted(claim.line_items, key=lambda line: line.line_number):
        line_checks, request = _line_rules(claim, item, ctx, ref_conn)
        checks.extend(line_checks)
        if request is not None:
            requests[item.line_number] = request
    review, review_checks = run_medical_review(ref_conn, requests, reviewer)
    checks.extend(review_checks)
    billed = claim.totals.total_billed or 0.0
    checks.append(
        _check(ref_conn, "AMOUNT_LIMIT", None, billed <= AMOUNT_LIMIT, "amount over review limit")
    )
    checks.append(
        _check(
            ref_conn,
            "SETTLEMENT_MODE",
            None,
            ctx.settlement_mode in SETTLEMENT_MODES,
            "settlement mode unknown",
        )
    )
    return checks, review


def _denied_lines(checks: list[RuleCheck]) -> dict[int, list[str]]:
    denied: dict[int, list[str]] = {}
    for check in checks:
        if check.result == "fail" and check.effect == "deny_line" and check.line is not None:
            denied.setdefault(check.line, []).append(check.reason_code or "CO-16")
    return denied


def price_claim(
    claim: ClaimRecord,
    checks: list[RuleCheck],
    ctx: ClaimContext,
    ref_conn,
    deny_codes: dict[int, list[str]] | None = None,
) -> ClaimRecord:
    """Return a copy of the claim with line adjudication and totals filled (spec FR-004/5).

    A line with no fee schedule rate is priced at its billed amount (only reachable after a
    reviewer accepts it, because a missing rate pends the claim).
    """
    priced_claim = claim.model_copy(deep=True)
    denied = deny_codes if deny_codes is not None else _denied_lines(checks)
    items = sorted(priced_claim.line_items, key=lambda line: line.line_number)
    inputs = []
    for item in items:
        system, code = item.service_code_system or "", item.service_code or ""
        oon = None
        if not ctx.in_network:
            proc = ref.procedure(ref_conn, system, code)
            benefit = ref.benefit(ref_conn, ctx.plan_name or "", proc["category"]) if proc else None
            oon = float(benefit["oon_coverage_pct"]) if benefit else 0.0
        inputs.append(
            LineInput(
                line_number=item.line_number,
                billed=item.total_charge or 0.0,
                rate=ref.fee(ref_conn, system, code, ctx.currency or ""),
                quantity=item.quantity or 1,
                denied=item.line_number in denied,
                oon_pct=oon,
            )
        )
    priced, _ = price_lines(
        inputs, deductible_remaining=ctx.deductible_start, copay_pct=ctx.copay_pct
    )
    for item, adj in zip(items, priced, strict=True):
        adj.adjustment_reason_codes = denied.get(item.line_number, []) + adj.adjustment_reason_codes
        item.adjudication = adj
    _fill_totals(priced_claim)
    return priced_claim


def _fill_totals(claim: ClaimRecord) -> None:
    lines = [item.adjudication for item in claim.line_items if item.adjudication]

    def total(name: str) -> float:
        return round(sum(getattr(adj, name) or 0.0 for adj in lines), 2)

    claim.totals.total_allowed = total("allowed_amount")
    claim.totals.total_plan_paid = total("plan_paid")
    claim.totals.total_patient_responsibility = total("patient_responsibility")


def _reason(check: RuleCheck) -> str:
    where = f" line {check.line}" if check.line is not None else ""
    return f"{check.rule}{where} ({check.detail})" if check.detail else f"{check.rule}{where}"


def decide(claim: ClaimRecord, checks: list[RuleCheck]) -> tuple[Outcome, list[str], list[str]]:
    """Return (outcome, reasons, pend_reasons) by code, never by the model (spec FR-006)."""
    fails = [c for c in checks if c.result == "fail"]
    denied = _denied_lines(checks)
    all_denied = bool(claim.line_items) and all(
        item.line_number in denied for item in claim.line_items
    )
    rejects = [_reason(c) for c in fails if c.effect == "reject_claim"]
    pends = [_reason(c) for c in fails if c.effect == "pend"]
    denies = [_reason(c) for c in fails if c.effect == "deny_line"]
    if rejects or all_denied:
        return "reject", rejects + denies, []
    if pends:
        return "pend", denies, pends
    return "pay", denies or ["all rules passed"], []


def _stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def adjudicate(
    claim: ClaimRecord,
    ref_conn,
    claims_conn,
    reviewer: MedicalReviewer | None = None,
) -> AdjudicatedClaim:
    """Check, price and decide one claim automatically."""
    ctx = claim_context(claim, ref_conn, claims_conn)
    checks, review = evaluate_rules(claim, ctx, ref_conn, reviewer)
    priced = price_claim(claim, checks, ctx, ref_conn)
    outcome, reasons, pend_reasons = decide(priced, checks)
    priced.status = STATUS_BY_OUTCOME[outcome]
    result = AdjudicationResult(
        outcome=outcome,
        decided_at=_stamp(),
        reasons=reasons,
        pend_reasons=pend_reasons,
        rule_trace=checks,
        medical_review=review,
    )
    return AdjudicatedClaim(claim=priced, result=result)


def reviewer_pay(
    adjudicated: AdjudicatedClaim, ref_conn, claims_conn, note: str | None, reviewer: str | None
) -> AdjudicatedClaim:
    """Apply a reviewer's pay: price again with the current deductible (spec FR-010)."""
    checks = adjudicated.result.rule_trace
    ctx = claim_context(adjudicated.claim, ref_conn, claims_conn)
    priced = price_claim(adjudicated.claim, checks, ctx, ref_conn)
    priced.status = STATUS_BY_OUTCOME["pay"]
    result = adjudicated.result.model_copy(
        update={
            "outcome": "pay",
            "decided_by": "reviewer",
            "decided_at": _stamp(),
            "reviewer": reviewer,
            "reviewer_note": note,
            "reasons": ["approved by reviewer"],
        }
    )
    return AdjudicatedClaim(claim=priced, result=result)


def deny_all(
    adjudicated: AdjudicatedClaim,
    ref_conn,
    note: str | None = None,
    reviewer: str | None = None,
) -> AdjudicatedClaim:
    """Apply a reviewer's reject: deny every line with the pend rules' reason codes."""
    checks = adjudicated.result.rule_trace
    pend_codes = [
        c.reason_code or "CO-16" for c in checks if c.result == "fail" and c.effect == "pend"
    ]
    codes = list(dict.fromkeys(pend_codes)) or ["CO-16"]
    claim = adjudicated.claim.model_copy(deep=True)
    for item in claim.line_items:
        item.adjudication = Adjudication(
            allowed_amount=0.0,
            deductible_applied=0.0,
            copay_applied=0.0,
            plan_paid=0.0,
            patient_responsibility=0.0,
            adjustment_reason_codes=codes,
        )
    _fill_totals(claim)
    claim.status = STATUS_BY_OUTCOME["reject"]
    result = adjudicated.result.model_copy(
        update={
            "outcome": "reject",
            "decided_by": "reviewer",
            "decided_at": _stamp(),
            "reviewer": reviewer,
            "reviewer_note": note,
            "reasons": ["rejected by reviewer"] + adjudicated.result.pend_reasons,
        }
    )
    return AdjudicatedClaim(claim=claim, result=result)
