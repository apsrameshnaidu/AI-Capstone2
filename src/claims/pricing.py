"""Line pricing for adjudication (spec 003 FR-004; data-model.md "Line pricing").

Plain Decimal arithmetic, rounded half up to 0.01 after every step. Lines are priced in the
order given, with the deductible carried from one line to the next. No AI, no framework.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from claims.models import Adjudication

CENT = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")


@dataclass(frozen=True)
class LineInput:
    """What pricing needs for one line.

    `rate` is the fee schedule rate per unit; None means the reviewer accepted the billed
    charge. `oon_pct` is the plan's out-of-network share, None for in-network lines.
    """

    line_number: int
    billed: float
    rate: float | None
    quantity: int = 1
    denied: bool = False
    oon_pct: float | None = None


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _dec(value: float) -> Decimal:
    return Decimal(str(value))


def _zero_line() -> Adjudication:
    return Adjudication(
        allowed_amount=0.0,
        deductible_applied=0.0,
        copay_applied=0.0,
        plan_paid=0.0,
        patient_responsibility=0.0,
    )


def price_lines(
    lines: list[LineInput], *, deductible_remaining: float, copay_pct: float
) -> tuple[list[Adjudication], float]:
    """Price each line and return the line adjudications and the deductible still remaining.

    Denied lines are all zero (the caller adds their reason codes). Pricing adds CO-45 when
    the allowed amount is below the billed amount, PR-1 for deductible and PR-2 for copay.
    """
    remaining = max(_dec(deductible_remaining), ZERO)
    pct = _dec(copay_pct)
    priced: list[Adjudication] = []
    for item in lines:
        if item.denied:
            priced.append(_zero_line())
            continue
        billed = _money(_dec(item.billed))
        if item.rate is None:
            allowed = billed
        else:
            allowed = min(billed, _money(_dec(item.rate) * max(item.quantity, 1)))
        deductible = min(allowed, remaining)
        remaining -= deductible
        copay = _money((allowed - deductible) * pct / HUNDRED)
        plan_paid = allowed - deductible - copay
        if item.oon_pct is not None:
            plan_paid = _money(plan_paid * _dec(item.oon_pct) / HUNDRED)
        codes = []
        if allowed < billed:
            codes.append("CO-45")
        if deductible > ZERO:
            codes.append("PR-1")
        if copay > ZERO:
            codes.append("PR-2")
        priced.append(
            Adjudication(
                allowed_amount=float(allowed),
                deductible_applied=float(deductible),
                copay_applied=float(copay),
                plan_paid=float(plan_paid),
                patient_responsibility=float(allowed - plan_paid),
                adjustment_reason_codes=codes,
            )
        )
    return priced, float(remaining)
