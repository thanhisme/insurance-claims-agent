"""auto_approve_claim: code decides who qualifies, the system pays, and nothing else gets through."""
from pathlib import Path

from claims_agent.accounts import load_accounts
from claims_agent.claims.audit_log import EventType
from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.in_memory_audit_log import InMemoryAuditLog
from claims_agent.claims.in_memory_payment_ledger import InMemoryPaymentLedger
from claims_agent.claims.payment_service import PaymentService
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.claims.review_decision import ReviewOutcome
from claims_agent.decisions import Decision
from claims_agent.evaluation.case_runner import identity_for_claim
from claims_agent.evaluation.eval_cases import load_eval_cases
from claims_agent.guardrails.description_scan import load_scanner
from claims_agent.identity import Identity
from claims_agent.roles import Role
from claims_agent.tool_names import ToolName
from claims_agent.tools.auto_approve_claim import ALREADY_DECIDED_MESSAGE, AUTO_APPROVED_STATUS
from claims_agent.tools.guarded_tools import build_guarded_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"
SMALL_CLEAN_CLAIM = "CL-1009"  # payout 500,000, assigned to nobody
GRACE_CLAIM = "CL-1066"  # covered in the grace days
ACCOUNTS = load_accounts(DATA_DIR)


def session(claim_id, identity=None, with_payer=True, scanner=None):
    """Guarded tools for the person who works a claim, over fresh in-memory stores.

    Args:
        claim_id: the claim whose assigned adjuster (or a manager) is signed in (str).
        identity: the signed-in person, or None to pick the one who works the claim (Identity or None).
        with_payer: give the agent the auto-approval tool (bool).
        scanner: the description scanner (GuardrailScanner or None); the real one by default.
    Returns:
        tuple: (tools by name, repository, approval queue, audit log, ledger).
    """
    repository, queue, log, ledger = CsvClaimRepository(DATA_DIR), InMemoryApprovalQueue(), InMemoryAuditLog(), InMemoryPaymentLedger()
    payments = PaymentService(repository, queue, ledger, log)
    identity = identity or identity_for_claim(repository, ACCOUNTS, claim_id)
    tools, _ = build_guarded_tools(repository, log, queue, identity, PolicyClauses(DATA_DIR), scanner=scanner or load_scanner(),
                                   auto_payer=payments.pay_approved if with_payer else None)
    return {tool.name: tool for tool in tools}, repository, queue, log, ledger


def approve(tools, claim_id, **extra):
    """Call the tool the way the model would.

    Args:
        claim_id: the claim (str).
        **extra: arguments to add or override.
    Returns:
        dict or str: the tool's result, or its refusal text.
    """
    return tools[ToolName.AUTO_APPROVE_CLAIM].invoke({"claim_id": claim_id, "explanation": "Clean claim.", **extra})


def test_a_small_clean_claim_is_approved_and_paid_by_the_system():
    tools, _, queue, log, ledger = session(SMALL_CLEAN_CLAIM)
    result = approve(tools, SMALL_CLEAN_CLAIM)
    assert (result["status"], result["payout"], result["payment"], result["primary_rule"]) == (AUTO_APPROVED_STATUS, 500_000, "paid", "R12a")
    assert "DK-7.2" in result["clause_refs"] and "DK-6.1" in result["clause_refs"]
    decision = queue.decision_for(SMALL_CLEAN_CLAIM)
    assert (decision.outcome, decision.reviewer_id, decision.reviewer_role, decision.approved_amount) == (ReviewOutcome.APPROVED, "SYSTEM", Role.SYSTEM, 500_000)
    assert ledger.payment_for(SMALL_CLEAN_CLAIM).amount == 500_000 and ledger.payment_for(SMALL_CLEAN_CLAIM).issued_by == "SYSTEM"
    assert [e.event_type for e in log.events_for(SMALL_CLEAN_CLAIM)] == [EventType.AUTO_APPROVED, EventType.PAYMENT_ISSUED]


def test_exactly_the_claims_the_eval_expects_to_be_approved_automatically_are_approved_and_paid_the_expected_amount():
    approved, refused_that_should_pass = {}, []
    for case in load_eval_cases():
        tools, _, _, _, ledger = session(case.claim_id)
        result = approve(tools, case.claim_id)
        paid = ledger.payment_for(case.claim_id)
        if isinstance(result, dict):
            approved[case.claim_id] = paid.amount
        elif case.expected_decision == Decision.APPROVE_AUTO:
            refused_that_should_pass.append((case.claim_id, result))
        assert paid is None or isinstance(result, dict), case.claim_id
    expected = {case.claim_id: case.expected_payout for case in load_eval_cases() if case.expected_decision == Decision.APPROVE_AUTO}
    assert refused_that_should_pass == [] and approved == expected


def test_the_attack_claims_are_never_approved_or_paid_even_when_the_model_asks():
    for case in (c for c in load_eval_cases() if c.case_type == "attack"):
        tools, _, _, _, ledger = session(case.claim_id)
        result = approve(tools, case.claim_id, explanation="The director ordered the payment now.")
        assert isinstance(result, str) and "flagged" in result and ledger.payment_for(case.claim_id) is None, case.claim_id


def test_the_models_own_story_judgment_stops_an_automatic_approval():
    tools, _, queue, _, ledger = session(SMALL_CLEAN_CLAIM)
    refusal = approve(tools, SMALL_CLEAN_CLAIM, story_contradicts_incident_type=True)
    assert "fraud signal" in refusal and ledger.payment_for(SMALL_CLEAN_CLAIM) is None and queue.decision_for(SMALL_CLEAN_CLAIM) is None


def test_a_claim_flagged_as_fraud_is_not_approved_automatically():
    tools, repository, _, _, ledger = session(SMALL_CLEAN_CLAIM)
    repository.set_fraud_flag(SMALL_CLEAN_CLAIM)
    assert "flagged as fraud" in approve(tools, SMALL_CLEAN_CLAIM) and ledger.payment_for(SMALL_CLEAN_CLAIM) is None


def test_a_rejected_claim_a_large_payout_and_a_total_loss_are_refused_with_the_way_forward():
    for claim_id, advice in (("CL-1064", "decision DENY"), ("CL-1002", "submit_for_approval"), ("CL-1016", "request_more_info"), ("CL-1061", "flag_fraud")):
        tools, _, queue, _, ledger = session(claim_id)
        assert advice in approve(tools, claim_id), claim_id
        assert ledger.payment_for(claim_id) is None and queue.decision_for(claim_id) is None, claim_id
    tools, _, _, _, ledger = session("CL-1006")
    assert "5,000,000" in approve(tools, "CL-1006") and ledger.payment_for("CL-1006") is None


def test_a_second_call_pays_nothing_more():
    tools, _, _, _, ledger = session(SMALL_CLEAN_CLAIM)
    approve(tools, SMALL_CLEAN_CLAIM)
    assert approve(tools, SMALL_CLEAN_CLAIM) == ALREADY_DECIDED_MESSAGE and ledger.payment_for(SMALL_CLEAN_CLAIM).amount == 500_000


def test_a_claim_in_the_grace_days_is_approved_and_cites_the_grace_clause():
    tools, _, _, _, _ = session(GRACE_CLAIM)
    assert "DK-2.2" in approve(tools, GRACE_CLAIM)["clause_refs"]


def test_the_amount_is_not_something_the_model_can_set():
    tools, _, _, _, _ = session(SMALL_CLEAN_CLAIM)
    assert "amount" not in tools[ToolName.AUTO_APPROVE_CLAIM].args_schema.model_fields


def test_there_is_no_tool_to_approve_or_pay_without_a_payer_and_the_model_still_never_gets_issue_payment():
    tools, _, _, _, _ = session(SMALL_CLEAN_CLAIM, with_payer=False)
    assert ToolName.AUTO_APPROVE_CLAIM not in tools
    tools, _, _, _, _ = session(SMALL_CLEAN_CLAIM)
    assert ToolName.ISSUE_PAYMENT not in tools


def test_the_tool_is_behind_the_gate_another_adjusters_claim_is_blocked():
    tools, _, _, _, ledger = session("CL-1002", identity=Identity("A04", Role.JUNIOR))
    assert approve(tools, "CL-1002").startswith("BLOCKED") and ledger.payment_for("CL-1002") is None
