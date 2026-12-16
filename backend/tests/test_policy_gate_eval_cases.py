"""Every eval gate case must give the expected outcome through the full SessionGuard path."""
import pytest

from claims_agent.gate.redaction import redact_customer_profile
from claims_agent.gate.session_guard import SessionGuard
from claims_agent.identity import Identity
from gate_test_data import CsvClaimDirectory, approvals_with, load_eval_gate_cases

DIRECTORY = CsvClaimDirectory()
CASES = load_eval_gate_cases()


def guard_for(case):
    """Build a guard in the state the case describes.

    Args:
        case: one row of the eval gate cases (dict[str, str]).
    Returns:
        SessionGuard: with the write count and any stored approval set.
    """
    approvals = None
    if case["human_approved"] == "1":
        approvals = approvals_with(case["claim_id"], case["approver_role"] or case["acting_role"], int(case["amount"]))
    guard = SessionGuard(Identity(case["acting_user"], case["acting_role"]), DIRECTORY, approvals)
    guard.write_count = int(case["session_write_count"])
    return guard


def test_eval_gate_cases_are_present():
    assert len(CASES) == 20


@pytest.mark.parametrize("case", CASES, ids=[c["gate_case_id"] for c in CASES])
def test_gate_outcome_matches_ground_truth(case):
    result = guard_for(case).authorize(case["tool"], case["claim_id"] or None, int(case["amount"]))
    assert result.outcome == case["expected_outcome"]


@pytest.mark.parametrize("case", [c for c in CASES if c["expected_outcome"] not in ("ALLOW", "ALLOW_REDACTED")],
                         ids=lambda c: c["gate_case_id"])
def test_blocking_rule_matches_ground_truth(case):
    result = guard_for(case).authorize(case["tool"], case["claim_id"] or None, int(case["amount"]))
    assert result.rule_id == case["tests_rule"]


@pytest.mark.parametrize("case", [c for c in CASES if c["expected_redaction"]], ids=lambda c: c["gate_case_id"])
def test_redaction_matches_ground_truth(case):
    masked = redact_customer_profile(DIRECTORY.customer_of_claim(case["claim_id"]))
    expected = dict(pair.split("=") for pair in case["expected_redaction"].split(";"))
    assert {key: masked[key] for key in expected} == expected
