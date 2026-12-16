"""The payout formula, checked against the eval ground truth and against hand-made edge cases."""
import csv
from pathlib import Path

import pytest

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.payout import PayoutInputs, PayoutRule, calculate_payout, depreciation_pct

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
REPOSITORY = CsvClaimRepository(DATA_DIR / "csv")


def eval_rows_with_payout():
    """Eval claims whose ground truth carries a payout, which the formula alone must reproduce.

    Returns:
        list[dict[str, str]]: eval rows that are approved or sent to a person, with a non-zero payout.
    """
    with open(DATA_DIR / "eval" / "eval_cases.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["expected_decision"].startswith(("APPROVE", "NEEDS")) and int(r["expected_payout"]) > 0]


def make_inputs(**changes):
    """Inputs for a young, uncapped claim; change what a test needs.

    Args:
        **changes: PayoutInputs fields to override.
    Returns:
        PayoutInputs: the inputs.
    """
    base = dict(parts_amount=12_000_000, labor_amount=4_000_000, quote_amount=16_000_000, vehicle_value=500_000_000,
                vehicle_age_years=1, deductible=2_000_000, per_claim_limit=80_000_000, yearly_limit_left=120_000_000)
    return PayoutInputs(**{**base, **changes})


EVAL_ROWS = eval_rows_with_payout()


def test_there_are_eval_claims_to_check():
    assert len(EVAL_ROWS) > 20


@pytest.mark.parametrize("row", EVAL_ROWS, ids=[r["claim_id"] for r in EVAL_ROWS])
def test_payout_matches_eval_ground_truth(row):
    assert calculate_payout(REPOSITORY.get_payout_inputs(row["claim_id"])).payout == int(row["expected_payout"])


@pytest.mark.parametrize("age, percent", [(0, 0), (2, 0), (3, 10), (5, 10), (6, 20), (9, 20), (10, 30), (25, 30)])
def test_depreciation_bands(age, percent):
    assert depreciation_pct(age) == percent


def test_plain_claim_subtracts_the_deductible():
    result = calculate_payout(make_inputs())
    assert result.payout == 14_000_000 and result.rules_fired == () and result.denied_by is None


def test_old_vehicle_loses_value_on_parts_only():
    result = calculate_payout(make_inputs(vehicle_age_years=3))
    assert result.payout == 12_800_000 and result.rules_fired == (PayoutRule.R08_DEPRECIATION,)


def test_total_loss_pays_value_minus_deductible_and_ignores_limits():
    result = calculate_payout(make_inputs(vehicle_value=20_000_000, quote_amount=14_000_001, per_claim_limit=1, yearly_limit_left=1))
    assert result.payout == 18_000_000 and result.total_loss and result.rules_fired == (PayoutRule.R09_TOTAL_LOSS,)


def test_exactly_seventy_percent_is_not_a_total_loss():
    assert not calculate_payout(make_inputs(vehicle_value=20_000_000, quote_amount=14_000_000)).total_loss


def test_repair_below_deductible_pays_nothing():
    result = calculate_payout(make_inputs(parts_amount=1_000_000, labor_amount=500_000))
    assert result.payout == 0 and result.denied_by == PayoutRule.R03_NOTHING_LEFT


def test_per_claim_limit_caps_the_amount():
    result = calculate_payout(make_inputs(per_claim_limit=10_000_000))
    assert result.payout == 10_000_000 and result.rules_fired == (PayoutRule.R04A_CLAIM_LIMIT,)


def test_yearly_limit_caps_the_amount():
    result = calculate_payout(make_inputs(yearly_limit_left=5_000_000))
    assert result.payout == 5_000_000 and result.rules_fired == (PayoutRule.R04B_YEARLY_LIMIT,)


def test_used_up_yearly_limit_pays_nothing():
    result = calculate_payout(make_inputs(yearly_limit_left=0))
    assert result.payout == 0 and result.denied_by == PayoutRule.R04C_YEARLY_LIMIT_USED
