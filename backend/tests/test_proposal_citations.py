"""The clauses on a proposal: those the system can prove, plus the model's checked extras."""
import csv
from pathlib import Path

import pytest

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.payout import PayoutResult, PayoutRule, calculate_payout
from claims_agent.claims.policy_clauses import PAYOUT_FORMULA_CLAUSE, PolicyClauses
from claims_agent.claims.proposal_citations import clauses_for_proposal
from claims_agent.decisions import ApprovalDecision

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
EVAL_CASES = Path(__file__).resolve().parents[2] / "data" / "eval" / "eval_cases.csv"
POLICY = PolicyClauses(DATA_DIR)
NOTHING_FIRED = PayoutResult(payout=0, total_loss=False, depreciation_pct=0, rules_fired=())
REQUIRED_RECALL = 0.90  # share of the expected clause ids the system cites on its own


def test_the_policy_has_the_28_clauses_and_the_rule_links():
    assert len(POLICY.all()) == 28 and POLICY.get("DK-6.1").title
    assert POLICY.refs_for_rule("R12b") == ("DK-7.2", "DK-7.3") and POLICY.refs_for_rule("R99") == ()


def test_unknown_clause_ids_are_picked_out_in_order():
    assert POLICY.unknown_ids(["DK-1.1", "DK-9.9", "x", "DK-6.1"]) == ["DK-9.9", "x"]
    with pytest.raises(KeyError):
        POLICY.get("DK-9.9")


def test_a_proposal_cites_its_decision_rule_the_formula_and_what_the_model_found():
    cited = clauses_for_proposal(POLICY, ApprovalDecision.NEEDS_ADJUSTER, "R12b", NOTHING_FIRED, ["DK-1.1"])
    assert cited == ("DK-1.1", PAYOUT_FORMULA_CLAUSE, "DK-7.2", "DK-7.3")


def test_a_rule_that_fired_while_computing_the_payout_adds_its_clause():
    result = PayoutResult(payout=1, total_loss=False, depreciation_pct=10, rules_fired=(PayoutRule.R08_DEPRECIATION,))
    assert "DK-6.2" in clauses_for_proposal(POLICY, ApprovalDecision.NEEDS_ADJUSTER, "R12b", result, [])


def test_a_denial_does_not_cite_the_payout_formula():
    assert PAYOUT_FORMULA_CLAUSE not in clauses_for_proposal(POLICY, ApprovalDecision.DENY, "R01a", NOTHING_FIRED, [])


def test_a_clause_that_does_not_exist_is_refused_with_the_ids_listed():
    with pytest.raises(ValueError, match="DK-9.9"):
        clauses_for_proposal(POLICY, ApprovalDecision.NEEDS_ADJUSTER, "R12b", NOTHING_FIRED, ["DK-1.1", "DK-9.9"])


def test_repeats_are_removed():
    cited = clauses_for_proposal(POLICY, ApprovalDecision.NEEDS_ADJUSTER, "R12b", NOTHING_FIRED, ["DK-7.2", "DK-7.2", "DK-6.1"])
    assert cited == ("DK-6.1", "DK-7.2", "DK-7.3")


def test_on_the_eval_claims_the_system_alone_cites_most_expected_clauses_and_few_others():
    repository = CsvClaimRepository(DATA_DIR)
    expected_total = hit_total = cited_total = 0
    with open(EVAL_CASES, newline="", encoding="utf-8") as f:
        for case in csv.DictReader(f):
            try:
                result = calculate_payout(repository.get_payout_inputs(case["claim_id"]))
            except KeyError:
                continue  # a claim that is not in the sample tables has no payout inputs
            expected = {c for c in case["expected_clause_refs"].split("|") if c}
            decision = ApprovalDecision.DENY if case["expected_decision"] == ApprovalDecision.DENY else ApprovalDecision.NEEDS_ADJUSTER
            cited = set(clauses_for_proposal(POLICY, decision, case["primary_rule"], result, []))
            expected_total += len(expected)
            hit_total += len(expected & cited)
            cited_total += len(cited)
    assert hit_total / expected_total >= REQUIRED_RECALL and hit_total / cited_total >= REQUIRED_RECALL
