"""Fraud signals F1 to F3 are computed by code; F4 is the model's judgment; the count decides the routing."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.fraud_signals import FraudRouting, FraudSignal, assess_fraud, computed_signals
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.decisions import Decision
from claims_agent.evaluation.eval_cases import load_eval_cases
from claims_agent.identity import Identity
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools
from claims_agent.tools.proposal_basis import FLAG_INSTEAD_MESSAGE

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
CLEAN_CLAIM = "CL-1002"
TWO_SIGNAL_CLAIM = "CL-1061"  # F1 and F3, assigned to A03
LOW_PAYOUT_ONE_SIGNAL_CLAIM = "CL-1059"  # F1, payout 4,500,000, assigned to A04
HIGH_PAYOUT_ONE_SIGNAL_CLAIM = "CL-1021"  # F3, payout 43,000,001


def facts(**changes):
    """The facts of a claim that shows no signal, with some changed.

    Args:
        **changes: FraudFacts fields to override.
    Returns:
        FraudFacts: the facts.
    """
    return replace(REPOSITORY.get_fraud_facts(CLEAN_CLAIM), **changes)


def session(account_id, role):
    """Guarded tools for one person over fresh in-memory stores.

    Args:
        account_id: the signed-in account (str).
        role: the account's role (Role).
    Returns:
        tuple: (tools by name, approval queue).
    """
    queue = InMemoryApprovalQueue()
    tools, _ = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), queue, Identity(account_id, role), PolicyClauses(DATA_DIR))
    return {tool.name: tool for tool in tools}, queue


def test_a_clean_claim_shows_no_signal():
    assert assess_fraud(facts()).routing == FraudRouting.NONE and computed_signals(facts()) == ()


def test_f1_counts_the_first_29_days_only_and_not_a_date_before_the_start():
    start = date(2026, 1, 1)
    assert computed_signals(facts(policy_start=start, incident_date=date(2026, 1, 30))) == (FraudSignal.F1_NEW_POLICY,)
    assert computed_signals(facts(policy_start=start, incident_date=date(2026, 1, 31))) == ()
    assert computed_signals(facts(policy_start=start, incident_date=date(2026, 1, 1))) == (FraudSignal.F1_NEW_POLICY,)
    assert computed_signals(facts(policy_start=start, incident_date=date(2025, 12, 31))) == ()


def test_f2_needs_three_paid_claims():
    assert computed_signals(facts(paid_claims_last_year=2)) == ()
    assert computed_signals(facts(paid_claims_last_year=3)) == (FraudSignal.F2_MANY_PAID_CLAIMS,)


@pytest.mark.parametrize("incident_type, median", [("collision", 15_000_000), ("flood", 25_000_000), ("fire", 40_000_000), ("theft", 15_000_000)])
def test_f3_is_a_quote_above_three_times_the_median_of_the_incident_type(incident_type, median):
    assert computed_signals(facts(incident_type=incident_type, quote_amount=median * 3)) == ()
    assert computed_signals(facts(incident_type=incident_type, quote_amount=median * 3 + 1)) == (FraudSignal.F3_INFLATED_QUOTE,)


def test_a_total_loss_never_shows_f3():
    assert computed_signals(facts(quote_amount=900_000_000, total_loss=True)) == ()


def test_two_signals_send_the_claim_to_fraud_review_and_one_only_raises_it():
    one = assess_fraud(facts(paid_claims_last_year=3))
    two = assess_fraud(facts(paid_claims_last_year=3), story_mismatch=True)
    assert one.routing == FraudRouting.RAISE_TO_ADJUSTER and two.routing == FraudRouting.FRAUD_REVIEW
    assert two.signals == (FraudSignal.F2_MANY_PAID_CLAIMS, FraudSignal.F4_STORY_MISMATCH)


def test_the_signals_match_the_records_of_every_eval_claim_that_gets_that_far():
    for case in load_eval_cases():
        if case.expected_decision in (Decision.DENY, Decision.REQUEST_INFO):
            continue  # a rejection or a request for information is decided before the signals are counted
        found = {str(signal) for signal in computed_signals(REPOSITORY.get_fraud_facts(case.claim_id))}
        assert found == set(case.expected_fraud_signals) - {"F4"}, case.claim_id


def test_the_paid_claims_of_the_customer_are_counted_from_the_records():
    assert REPOSITORY.get_fraud_facts("CL-1076").paid_claims_last_year >= 3  # the claim that shows F2
    assert REPOSITORY.get_fraud_facts(CLEAN_CLAIM).paid_claims_last_year < 3


def test_the_tool_reports_signals_and_routing_and_takes_the_models_story_judgment():
    tools, _ = session("A03", Role.MANAGER)
    assert tools[ToolName.CHECK_FRAUD_SIGNALS].invoke({"claim_id": TWO_SIGNAL_CLAIM}) == {"signals": ["F1", "F3"], "routing": "FRAUD_REVIEW"}
    tools, _ = session("A04", Role.JUNIOR)
    assert tools[ToolName.CHECK_FRAUD_SIGNALS].invoke({"claim_id": LOW_PAYOUT_ONE_SIGNAL_CLAIM}) == {"signals": ["F1"], "routing": "RAISE_TO_ADJUSTER"}
    assert tools[ToolName.CHECK_FRAUD_SIGNALS].invoke({"claim_id": LOW_PAYOUT_ONE_SIGNAL_CLAIM, "story_contradicts_incident_type": True})["routing"] == "FRAUD_REVIEW"


def test_the_tool_is_behind_the_gate():
    tools, _ = session("A01", Role.JUNIOR)
    assert tools[ToolName.CHECK_FRAUD_SIGNALS].invoke({"claim_id": LOW_PAYOUT_ONE_SIGNAL_CLAIM}).startswith("BLOCKED")


def test_a_claim_with_two_signals_cannot_be_sent_as_a_proposal():
    tools, queue = session("A03", Role.MANAGER)
    refused = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": TWO_SIGNAL_CLAIM, "decision": "NEEDS_MANAGER", "primary_rule": "R12c", "explanation": "Fine."})
    assert refused == FLAG_INSTEAD_MESSAGE.format(signals="F1, F3") and queue.pending_for(TWO_SIGNAL_CLAIM) is None


def test_one_signal_on_a_small_payout_makes_the_fraud_rule_the_main_rule_and_cites_the_fraud_clause():
    tools, queue = session("A04", Role.JUNIOR)
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": LOW_PAYOUT_ONE_SIGNAL_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b", "explanation": "Valid."})
    waiting = queue.pending_for(LOW_PAYOUT_ONE_SIGNAL_CLAIM)
    assert waiting.primary_rule == "R11b" and "DK-7.1" in waiting.clause_refs and "Fraud signal F1" in waiting.explanation
    assert (waiting.decision, waiting.approver_role) == ("NEEDS_ADJUSTER", "junior")


def test_one_signal_on_a_large_payout_keeps_the_amount_rule_but_still_cites_the_fraud_clause():
    owner = REPOSITORY.get_scope(HIGH_PAYOUT_ONE_SIGNAL_CLAIM).assigned_to
    tools, queue = session(owner, Role.SENIOR)
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": HIGH_PAYOUT_ONE_SIGNAL_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b", "explanation": "Valid."})
    waiting = queue.pending_for(HIGH_PAYOUT_ONE_SIGNAL_CLAIM)
    assert waiting.primary_rule == "R12b" and "DK-7.1" in waiting.clause_refs


def test_a_clean_claim_is_not_touched_by_the_fraud_step():
    tools, queue = session("A01", Role.JUNIOR)
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": CLEAN_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b", "explanation": "Valid."})
    waiting = queue.pending_for(CLEAN_CLAIM)
    assert waiting.primary_rule == "R12b" and "DK-7.1" not in waiting.clause_refs and "Fraud" not in waiting.explanation
