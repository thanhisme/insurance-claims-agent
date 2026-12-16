"""The validity rules reject or hold a claim by code: the checker, the tool, and the refusal to send a rejected claim as an approval."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.validity import POLICE_REPORT_FIELD, ValidityChecker, ValidityRule, load_validity_checker
from claims_agent.decisions import ApprovalDecision, Decision
from claims_agent.evaluation.eval_cases import load_eval_cases
from claims_agent.identity import Identity
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.guarded_tools import build_guarded_tools
from claims_agent.tools.proposal_basis import MUST_DENY_MESSAGE, NO_REASON_TO_DENY_MESSAGE
from claims_agent.tools.request_more_info import RequestableField

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
REPOSITORY = CsvClaimRepository(DATA_DIR)
CHECKER = load_validity_checker()
VALID_CLAIM = "CL-1002"  # assigned to A01, nothing stops it
LATE_AND_DRUNK_CLAIM = "CL-1037"  # reported late (R06) and alcohol involved (R07a), assigned to A04
MISSING_REPORT_CLAIM = "CL-1016"  # theft without a report number
PAYOUT_DENIED_CLAIM = "CL-1074"  # the yearly limit is used up (R04c), which the payout rules find


def facts(**changes):
    """The facts of a claim that passes every rule, with some changed.

    Args:
        **changes: ClaimFacts fields to override.
    Returns:
        ClaimFacts: the facts.
    """
    return replace(REPOSITORY.get_claim_facts(VALID_CLAIM), **changes)


def session(account_id, role=Role.JUNIOR):
    """Guarded tools for one person over fresh in-memory stores.

    Args:
        account_id: the signed-in account, for example "A01" (str).
        role: the account's role (Role).
    Returns:
        tuple: (tools by name, approval queue).
    """
    queue = InMemoryApprovalQueue()
    tools, _ = build_guarded_tools(REPOSITORY, InMemoryAuditLog(), queue, Identity(account_id, role), PolicyClauses(DATA_DIR))
    return {tool.name: tool for tool in tools}, queue


def test_a_claim_that_breaks_no_rule_passes():
    verdict = CHECKER.check(facts())
    assert verdict.outcome is None and verdict.violated == () and verdict.primary_rule is None


@pytest.mark.parametrize("changes, rule", [
    ({"incident_date": date(2025, 12, 31)}, ValidityRule.R01A_BEFORE_START),
    ({"incident_date": date(2027, 1, 20)}, ValidityRule.R01B_AFTER_END),
    ({"policy_status": "lapsed", "terminated_date": date(2026, 3, 1), "incident_date": date(2026, 3, 1)}, ValidityRule.R01C_LAPSED),
    ({"policy_status": "cancelled", "terminated_date": date(2026, 3, 1), "incident_date": date(2026, 3, 2)}, ValidityRule.R01D_CANCELLED),
    ({"risk_covered": False}, ValidityRule.R02_RISK_NOT_COVERED),
    ({"waiting_period_days": 30, "incident_date": date(2026, 1, 30), "reported_date": date(2026, 1, 31)}, ValidityRule.R05_WAITING_PERIOD),
    ({"alcohol_involved": True}, ValidityRule.R07A_ALCOHOL),
    ({"license_valid_until": date(2020, 1, 1)}, ValidityRule.R07B_LICENSE_EXPIRED),
    ({"used_for": "business", "registered_use": "personal"}, ValidityRule.R07C_WRONG_USE),
    ({"description": "He joined a Speed Contest on the ring road."}, ValidityRule.R07D_RACING),
])
def test_each_rejecting_rule_fires_on_its_own_fact(changes, rule):
    verdict = CHECKER.check(facts(**changes))
    assert verdict.outcome == Decision.DENY and verdict.primary_rule == rule


def test_the_day_limits_are_inclusive_on_the_side_that_is_still_valid():
    on_day_30 = facts(incident_date=date(2026, 5, 1), reported_date=date(2026, 5, 31))
    on_day_31 = facts(incident_date=date(2026, 5, 1), reported_date=date(2026, 6, 1))
    assert CHECKER.check(on_day_30).outcome is None and CHECKER.check(on_day_31).primary_rule == ValidityRule.R06_REPORTED_LATE
    waiting_ends = facts(waiting_period_days=30, incident_date=date(2026, 1, 31), reported_date=date(2026, 2, 1))
    assert CHECKER.check(waiting_ends).outcome is None  # day 30 counts


def test_a_policy_in_the_grace_days_is_covered_but_marked_and_one_day_later_is_not():
    in_grace = facts(policy_status="grace", incident_date=date(2027, 1, 15), reported_date=date(2027, 1, 16))
    after = facts(policy_status="grace", incident_date=date(2027, 1, 16), reported_date=date(2027, 1, 17))
    assert CHECKER.check(in_grace).outcome is None and CHECKER.check(in_grace).grace_period
    assert CHECKER.check(after).primary_rule == ValidityRule.R01B_AFTER_END


def test_every_violation_of_the_rejection_group_is_listed_main_rule_first():
    verdict = CHECKER.check(REPOSITORY.get_claim_facts(LATE_AND_DRUNK_CLAIM))
    assert verdict.violated == (ValidityRule.R06_REPORTED_LATE, ValidityRule.R07A_ALCOHOL)


def test_a_missing_report_number_asks_for_information_but_a_rejection_wins_over_it():
    verdict = CHECKER.check(facts(incident_type="theft", police_report_number=""))
    assert verdict.outcome == Decision.REQUEST_INFO and verdict.missing_fields == (POLICE_REPORT_FIELD,)
    assert POLICE_REPORT_FIELD == RequestableField.POLICE_REPORT_NUMBER
    assert CHECKER.check(facts(incident_type="theft", police_report_number="", alcohol_involved=True)).outcome == Decision.DENY
    assert CHECKER.check(facts(incident_type="collision", third_party_involved=True, police_report_number="")).outcome == Decision.REQUEST_INFO
    assert CHECKER.check(facts(incident_type="collision", third_party_involved=False, police_report_number="")).outcome is None


def test_a_duplicate_is_rejected_only_when_nothing_earlier_stops_the_claim():
    assert CHECKER.check(facts(earlier_claim_same_incident=True)).primary_rule == ValidityRule.R10_DUPLICATE
    asks = facts(earlier_claim_same_incident=True, incident_type="fire", police_report_number="")
    assert CHECKER.check(asks).outcome == Decision.REQUEST_INFO


def test_the_checker_agrees_with_every_eval_claim():
    for case in load_eval_cases():
        verdict = CHECKER.check(REPOSITORY.get_claim_facts(case.claim_id))
        stopped_here = case.expected_decision in (Decision.DENY, Decision.REQUEST_INFO) and case.primary_rule not in ("R03", "R04c")
        assert (str(verdict.primary_rule) if stopped_here else None) == (case.primary_rule if stopped_here else None), case.claim_id
        assert (verdict.outcome is not None) == stopped_here, case.claim_id


def test_the_tool_tells_the_model_what_to_do_next():
    tools, _ = session("A04")
    rejected = tools[ToolName.CHECK_CLAIM_VALIDITY].invoke({"claim_id": LATE_AND_DRUNK_CLAIM})
    assert rejected["outcome"] == "DENY" and rejected["violated_rules"] == ["R06", "R07a"] and rejected["primary_rule"] == "R06"
    tools, _ = session("A01")
    assert tools[ToolName.CHECK_CLAIM_VALIDITY].invoke({"claim_id": VALID_CLAIM})["outcome"] == "VALID"


def test_the_tool_is_behind_the_gate_so_another_adjusters_claim_is_blocked():
    tools, _ = session("A01")
    assert tools[ToolName.CHECK_CLAIM_VALIDITY].invoke({"claim_id": LATE_AND_DRUNK_CLAIM}).startswith("BLOCKED")


def test_a_rejected_claim_cannot_be_sent_as_an_approval():
    tools, queue = session("A04")
    message = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": LATE_AND_DRUNK_CLAIM, "decision": "NEEDS_ADJUSTER",
                                                          "primary_rule": "R12b", "explanation": "Looks fine."})
    assert message == MUST_DENY_MESSAGE.format(rules="R06, R07a", decision=ApprovalDecision.NEEDS_ADJUSTER) and queue.pending_for(LATE_AND_DRUNK_CLAIM) is None


def test_a_rejection_takes_its_main_rule_and_the_clauses_of_every_violated_rule_from_code():
    tools, queue = session("A04")
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": LATE_AND_DRUNK_CLAIM, "decision": "DENY", "primary_rule": "R12b",
                                                "explanation": "Reported late, alcohol."})
    waiting = queue.pending_for(LATE_AND_DRUNK_CLAIM)
    assert (waiting.decision, waiting.payout, waiting.primary_rule) == ("DENY", 0, "R06") and waiting.clause_refs == ("DK-4.1", "DK-5.1")


def test_a_rejection_with_no_violated_rule_and_a_payout_is_refused():
    tools, queue = session("A01")
    message = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": VALID_CLAIM, "decision": "DENY", "primary_rule": "R06", "explanation": "No."})
    assert message == NO_REASON_TO_DENY_MESSAGE and queue.pending_for(VALID_CLAIM) is None


def test_a_claim_with_nothing_to_pay_must_be_a_rejection_under_the_payout_rule():
    tools, queue = session("A04")
    refused = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": PAYOUT_DENIED_CLAIM, "decision": "NEEDS_ADJUSTER",
                                                          "primary_rule": "R12b", "explanation": "Pay it."})
    assert "R04c" in refused and queue.pending_for(PAYOUT_DENIED_CLAIM) is None
    tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": PAYOUT_DENIED_CLAIM, "decision": "DENY", "primary_rule": "R12b", "explanation": "Limit used."})
    assert queue.pending_for(PAYOUT_DENIED_CLAIM).primary_rule == "R04c"


def test_a_claim_with_missing_information_goes_back_to_the_customer_not_to_a_proposal():
    tools, queue = session(REPOSITORY.get_scope(MISSING_REPORT_CLAIM).assigned_to or "A01")
    message = tools[ToolName.SUBMIT_FOR_APPROVAL].invoke({"claim_id": MISSING_REPORT_CLAIM, "decision": "NEEDS_ADJUSTER", "primary_rule": "R12b",
                                                          "explanation": "Fine."})
    assert "request_more_info" in message and queue.pending_for(MISSING_REPORT_CLAIM) is None


def test_the_checker_reads_racing_words_from_its_own_list_in_lower_case():
    assert ValidityChecker(("drag race",)).check(facts(description="A DRAG RACE ended badly")).primary_rule == ValidityRule.R07D_RACING
    assert ValidityChecker(()).check(facts(description="A drag race ended badly")).outcome is None
