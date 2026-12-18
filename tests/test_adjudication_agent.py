"""Tests for the Adjudication Agent: rules, pricing of a claim and the decision."""

import sqlite3

import pytest

from claims.adjudication_db import add_deductible
from claims.adjudication_models import MedicalReviewAnswer, MedicalReviewRequest
from claims.agents.adjudication_agent import adjudicate, claim_context, deny_all
from tests.adjudication_factories import claims_db, make_claim, reference_db


@pytest.fixture
def ref() -> sqlite3.Connection:
    return reference_db()


@pytest.fixture
def cdb() -> sqlite3.Connection:
    return claims_db()


def failed(result, rule: str) -> list:
    return [c for c in result.rule_trace if c.rule == rule and c.result == "fail"]


def test_clean_claim_pays_with_corrected_example_amounts(ref, cdb) -> None:
    done = adjudicate(make_claim(), ref, cdb)
    assert done.result.outcome == "pay"
    assert done.claim.status == "approved"
    line1, line2 = (item.adjudication for item in done.claim.line_items)
    assert (line1.allowed_amount, line1.deductible_applied, line1.plan_paid) == (
        1100.0,
        1100.0,
        0.0,
    )
    assert (line2.deductible_applied, line2.copay_applied, line2.plan_paid) == (400.0, 55.0, 495.0)
    totals = done.claim.totals
    assert (totals.total_allowed, totals.total_plan_paid) == (2050.0, 495.0)
    assert totals.total_patient_responsibility == 1555.0
    assert done.result.medical_review.method == "rules"


def test_deductible_already_used_is_not_applied_again(ref, cdb) -> None:
    add_deductible(cdb, "POL-IND-000001", 2026, 1500.0)
    done = adjudicate(make_claim(), ref, cdb)
    assert done.claim.totals.total_plan_paid == 1845.0  # 90% of 2050


def test_unknown_or_header_diagnosis_denies_line(ref, cdb) -> None:
    claim = make_claim([("99213", 1200.0, [2]), ("87880", 950.0, [1])], diagnoses=["J06.9", "J06"])
    done = adjudicate(claim, ref, cdb)
    assert done.result.outcome == "pay"
    first = done.claim.line_items[0].adjudication
    assert first.plan_paid == 0.0
    assert "CO-16" in first.adjustment_reason_codes
    assert failed(done.result, "DX_VALID")[0].line == 1


def test_excluded_line_denied_other_line_paid(ref, cdb) -> None:
    claim = make_claim([("15780", 40000.0, [1]), ("99213", 1200.0, [1])])
    done = adjudicate(claim, ref, cdb)
    assert done.result.outcome == "pay"
    assert done.claim.line_items[0].adjudication.adjustment_reason_codes == ["CO-96"]
    assert done.claim.line_items[1].adjudication.allowed_amount == 1100.0


def test_every_line_denied_rejects(ref, cdb) -> None:
    claim = make_claim(
        [("93000", 600.0, [1])], policy_number="POL-IND-000002", patient_id="PAT-20001"
    )
    done = adjudicate(claim, ref, cdb)  # Basic Shield does not cover diagnostic
    assert done.result.outcome == "reject"
    assert done.claim.status == "denied"
    assert done.claim.totals.total_plan_paid == 0.0
    assert done.claim.line_items[0].adjudication.adjustment_reason_codes == ["CO-204"]


def test_out_of_network_with_no_coverage_denies(ref, cdb) -> None:
    claim = make_claim(
        [("99213", 500.0, [1])],
        policy_number="POL-IND-000002",
        patient_id="PAT-20001",
        in_network=False,
    )
    done = adjudicate(claim, ref, cdb)
    assert done.result.outcome == "reject"
    assert failed(done.result, "OON_COVERED")


def test_out_of_network_share_applied(ref, cdb) -> None:
    add_deductible(cdb, "POL-IND-000001", 2026, 1500.0)
    done = adjudicate(make_claim([("99213", 1100.0, [1])], in_network=False), ref, cdb)
    adj = done.claim.line_items[0].adjudication
    assert adj.plan_paid == 594.0  # (1100 - 110) x 60%
    assert adj.patient_responsibility == 506.0


def test_rule_effect_comes_from_decision_rules_table(ref, cdb) -> None:
    ref.execute("UPDATE \"decisionRules\" SET effect = 'pend' WHERE rule_id = 'EXCLUDED'")
    claim = make_claim([("15780", 40000.0, [1]), ("99213", 1200.0, [1])])
    done = adjudicate(claim, ref, cdb)
    assert done.result.outcome == "pend"
    assert any("EXCLUDED" in reason for reason in done.result.pend_reasons)


def test_claim_context_uses_reference_policy(ref, cdb) -> None:
    ctx = claim_context(make_claim(), ref, cdb)
    assert (ctx.plan_name, ctx.copay_pct, ctx.deductible_start) == (
        "Comprehensive Care Plus",
        10.0,
        1500.0,
    )
    assert ctx.settlement_mode == "reimbursement"


def test_deny_all_uses_pend_rule_reason_codes(ref, cdb) -> None:
    claim = make_claim([("71046", 1800.0, [1])])  # imaging needs prior auth
    done = adjudicate(claim, ref, cdb)
    assert done.result.outcome == "pend"
    rejected = deny_all(done, ref)
    assert rejected.claim.line_items[0].adjudication.adjustment_reason_codes == ["CO-197"]
    assert rejected.claim.totals.total_plan_paid == 0.0


# --- Medical review (US3) -------------------------------------------------------------
# 71046 (chest x-ray) with only I10 (hypertension) is outside the consistency rules,
# so it is a borderline pair for the reviewer. Family Plus has no prior auth for imaging.
def borderline_claim():
    return make_claim(
        [("71046", 1800.0, [1])],
        diagnoses=["I10"],
        policy_number="POL-IND-000003",
        patient_id="PAT-30002",
    )


class FakeReviewer:
    def __init__(self, answer: MedicalReviewAnswer | Exception) -> None:
        self.answer, self.requests = answer, []

    def __call__(self, request: MedicalReviewRequest) -> MedicalReviewAnswer:
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_matching_diagnoses_do_not_call_the_reviewer(ref, cdb) -> None:
    fake = FakeReviewer(MedicalReviewAnswer(consistent=False, confidence=1.0))
    done = adjudicate(make_claim(), ref, cdb, fake)
    assert fake.requests == []
    assert done.result.medical_review.method == "rules"


def test_confident_consistent_answer_clears_borderline_line(ref, cdb) -> None:
    fake = FakeReviewer(MedicalReviewAnswer(consistent=True, confidence=0.9))
    done = adjudicate(borderline_claim(), ref, cdb, fake)
    assert done.result.outcome == "pay"
    assert done.result.medical_review.method == "groq"


@pytest.mark.parametrize(
    "answer",
    [
        MedicalReviewAnswer(consistent=False, concerns=["x-ray not indicated"], confidence=0.9),
        MedicalReviewAnswer(consistent=True, confidence=0.5),
    ],
)
def test_inconsistent_or_unsure_answer_pends(ref, cdb, answer) -> None:
    done = adjudicate(borderline_claim(), ref, cdb, FakeReviewer(answer))
    assert done.result.outcome == "pend"
    assert any("DX_PROCEDURE_MATCH" in reason for reason in done.result.pend_reasons)
    assert done.result.medical_review.method == "groq"


def test_reviewer_failure_pends_and_counts_as_groq(ref, cdb) -> None:
    done = adjudicate(borderline_claim(), ref, cdb, FakeReviewer(RuntimeError("down")))
    assert done.result.outcome == "pend"
    assert done.result.medical_review.method == "groq"
    assert "medical review failed: RuntimeError" in done.result.medical_review.concerns


def test_no_reviewer_pends_for_a_person(ref, cdb) -> None:
    done = adjudicate(borderline_claim(), ref, cdb, None)
    assert done.result.outcome == "pend"
    assert done.result.medical_review.method == "human"
    assert "DX_PROCEDURE_MATCH line 1 (medical review needs a person)" in done.result.pend_reasons


def test_reviewer_sees_codes_only_no_patient_details(ref, cdb) -> None:
    fake = FakeReviewer(MedicalReviewAnswer(consistent=True, confidence=0.9))
    adjudicate(borderline_claim(), ref, cdb, fake)
    sent = fake.requests[0].model_dump_json()
    assert "71046" in sent and "I10" in sent
    for secret in ("PAT-30002", "Synthetic Patient", "1992-04-22", "POL-IND-000003"):
        assert secret not in sent


def test_reviewer_cannot_override_reject_or_deny(ref, cdb) -> None:
    always_yes = FakeReviewer(MedicalReviewAnswer(consistent=True, confidence=1.0))
    claim = make_claim(
        [("93000", 600.0, [1])],
        policy_number="POL-IND-000002",
        patient_id="PAT-20001",
        diagnoses=["J06.9"],
    )
    done = adjudicate(claim, ref, cdb, always_yes)
    assert done.result.outcome == "reject"  # not covered stays denied (SC-004)
