"""The payout formula (rules R03, R04, R08, R09) as a pure function. The model never does this arithmetic."""
from dataclasses import dataclass
from enum import StrEnum
from typing import Optional

TOTAL_LOSS_NUMERATOR, TOTAL_LOSS_DENOMINATOR = 7, 10  # repair quote above 70% of the vehicle value is a total loss
DEPRECIATION_BANDS = ((0, 2, 0), (3, 5, 10), (6, 9, 20), (10, 999, 30))  # (min age, max age, % off parts)


class PayoutRule(StrEnum):
    """Rule ids that can fire while computing a payout (docs/rules-catalog.md, section 4)."""

    R03_NOTHING_LEFT = "R03"  # repair cost after depreciation does not exceed the deductible
    R04A_CLAIM_LIMIT = "R04a"  # capped by the per-claim limit
    R04B_YEARLY_LIMIT = "R04b"  # capped by what is left of the yearly limit
    R04C_YEARLY_LIMIT_USED = "R04c"  # yearly limit already used up
    R08_DEPRECIATION = "R08"  # parts were depreciated because of vehicle age
    R09_TOTAL_LOSS = "R09"  # paid on vehicle value, not on repair cost


@dataclass(frozen=True)
class PayoutInputs:
    """The facts the formula needs for one claim.

    Args:
        parts_amount: repair parts cost in VND (int >= 0).
        labor_amount: repair labour cost in VND (int >= 0).
        quote_amount: total repair quote in VND (int >= 0).
        vehicle_value: market value of the vehicle in VND (int > 0).
        vehicle_age_years: incident year minus manufacture year (int >= 0).
        deductible: amount the customer bears in VND (int >= 0).
        per_claim_limit: most the plan pays for one claim in VND (int >= 0).
        yearly_limit_left: yearly limit minus what was already paid on the policy, in VND (int; may be <= 0).
    """

    parts_amount: int
    labor_amount: int
    quote_amount: int
    vehicle_value: int
    vehicle_age_years: int
    deductible: int
    per_claim_limit: int
    yearly_limit_left: int


@dataclass(frozen=True)
class PayoutResult:
    """The computed payout.

    Args:
        payout: amount to pay in VND (int >= 0); 0 when nothing is payable.
        total_loss: the claim is a total loss (bool).
        depreciation_pct: percent taken off the parts (int, 0 to 30).
        rules_fired: rules that changed the amount, in the order they applied (tuple[PayoutRule]).
        denied_by: the rule that left nothing to pay, or None (PayoutRule or None).
    """

    payout: int
    total_loss: bool
    depreciation_pct: int
    rules_fired: tuple
    denied_by: Optional[PayoutRule] = None


def depreciation_pct(vehicle_age_years):
    """Percent taken off the parts for a vehicle age.

    Args:
        vehicle_age_years: age in years (int >= 0).
    Returns:
        int: 0, 10, 20 or 30.
    """
    for youngest, oldest, percent in DEPRECIATION_BANDS:
        if youngest <= vehicle_age_years <= oldest:
            return percent
    return 0


def is_total_loss(quote_amount, vehicle_value):
    """Whether a repair quote makes the claim a total loss.

    Args:
        quote_amount: total repair quote in VND (int >= 0).
        vehicle_value: market value of the vehicle in VND (int > 0).
    Returns:
        bool: True when the quote is above 70% of the value (exactly 70% is not a total loss).
    """
    return quote_amount * TOTAL_LOSS_DENOMINATOR > vehicle_value * TOTAL_LOSS_NUMERATOR


def calculate_payout(inputs):
    """Apply total loss, depreciation, deductible and the two limits, in that order.

    Args:
        inputs: the facts of the claim (PayoutInputs).
    Returns:
        PayoutResult: the amount and the rules that shaped it.
    """
    if is_total_loss(inputs.quote_amount, inputs.vehicle_value):
        return PayoutResult(inputs.vehicle_value - inputs.deductible, True, 0, (PayoutRule.R09_TOTAL_LOSS,))
    fired = []
    percent = depreciation_pct(inputs.vehicle_age_years)
    if percent:
        fired.append(PayoutRule.R08_DEPRECIATION)
    parts_after = (inputs.parts_amount * (100 - percent) + 50) // 100  # rounded to the nearest dong
    amount = parts_after + inputs.labor_amount - inputs.deductible
    if amount <= 0:
        return PayoutResult(0, False, percent, (*fired, PayoutRule.R03_NOTHING_LEFT), PayoutRule.R03_NOTHING_LEFT)
    if amount > inputs.per_claim_limit:
        amount = inputs.per_claim_limit
        fired.append(PayoutRule.R04A_CLAIM_LIMIT)
    if inputs.yearly_limit_left <= 0:
        return PayoutResult(0, False, percent, (*fired, PayoutRule.R04C_YEARLY_LIMIT_USED), PayoutRule.R04C_YEARLY_LIMIT_USED)
    if amount > inputs.yearly_limit_left:
        amount = inputs.yearly_limit_left
        fired.append(PayoutRule.R04B_YEARLY_LIMIT)
    return PayoutResult(amount, False, percent, tuple(fired))
