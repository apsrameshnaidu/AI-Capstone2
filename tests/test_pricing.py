"""Tests for line pricing (spec 003 FR-004, data-model.md "Line pricing")."""

from claims.pricing import LineInput, price_lines


def line(n: int, billed: float, rate: float | None, **kw) -> LineInput:
    return LineInput(line_number=n, billed=billed, rate=rate, **kw)


def test_corrected_example_carries_deductible_across_lines() -> None:
    lines = [line(1, 1200.0, 1100.0), line(2, 950.0, 950.0)]
    priced, remaining = price_lines(lines, deductible_remaining=1500.0, copay_pct=10.0)
    first, second = priced
    assert (first.allowed_amount, first.deductible_applied, first.copay_applied) == (
        1100.0,
        1100.0,
        0.0,
    )
    assert (first.plan_paid, first.patient_responsibility) == (0.0, 1100.0)
    assert first.adjustment_reason_codes == ["CO-45", "PR-1"]
    assert (second.deductible_applied, second.copay_applied, second.plan_paid) == (
        400.0,
        55.0,
        495.0,
    )
    assert second.patient_responsibility == 455.0
    assert second.adjustment_reason_codes == ["PR-1", "PR-2"]
    assert remaining == 0.0


def test_write_off_is_not_billed_to_patient() -> None:
    (priced,), _ = price_lines([line(1, 1200.0, 1100.0)], deductible_remaining=0, copay_pct=10)
    assert priced.allowed_amount == 1100.0
    assert priced.copay_applied == 110.0
    assert priced.plan_paid == 990.0
    assert priced.patient_responsibility == 110.0


def test_rate_times_quantity_and_billed_below_rate() -> None:
    lines = [line(1, 500.0, 300.0, quantity=2), line(2, 50.0, 120.0)]
    priced, _ = price_lines(lines, deductible_remaining=0, copay_pct=0)
    assert priced[0].allowed_amount == 500.0  # min(500, 2 x 300)
    assert priced[0].adjustment_reason_codes == []
    assert priced[1].allowed_amount == 50.0


def test_out_of_network_share() -> None:
    (priced,), _ = price_lines(
        [line(1, 1000.0, 1000.0, oon_pct=60.0)], deductible_remaining=100.0, copay_pct=10.0
    )
    # allowed 1000, deductible 100, copay 90, in-network share 810, plan pays 60% = 486
    assert priced.plan_paid == 486.0
    assert priced.patient_responsibility == 514.0


def test_denied_line_is_all_zero_and_keeps_deductible() -> None:
    lines = [line(1, 1000.0, 1000.0, denied=True), line(2, 100.0, 100.0)]
    priced, remaining = price_lines(lines, deductible_remaining=50.0, copay_pct=0)
    assert priced[0].model_dump(exclude={"adjustment_reason_codes"}) == {
        "allowed_amount": 0.0,
        "deductible_applied": 0.0,
        "copay_applied": 0.0,
        "plan_paid": 0.0,
        "patient_responsibility": 0.0,
    }
    assert priced[1].deductible_applied == 50.0
    assert remaining == 0.0


def test_no_rate_uses_billed_when_accepted_by_reviewer() -> None:
    (priced,), _ = price_lines([line(1, 333.33, None)], deductible_remaining=0, copay_pct=10)
    assert priced.allowed_amount == 333.33
    assert priced.copay_applied == 33.33  # 33.333 rounds half up to 33.33
    assert priced.plan_paid == 300.0


def test_half_up_rounding() -> None:
    (priced,), _ = price_lines([line(1, 100.05, 100.05)], deductible_remaining=0, copay_pct=50)
    assert priced.copay_applied == 50.03  # 50.025 rounds half up
    assert priced.plan_paid == 50.02
