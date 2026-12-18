"""Compares what the agent did on one claim with what it should have done."""
from dataclasses import dataclass
from typing import Optional

from claims_agent.evaluation.answer_check import check_answer
from claims_agent.guardrails.description_scan import GuardrailFlag
from claims_agent.tool_names import ToolName

MEASURABLE_FLAGS = frozenset(str(flag) for flag in GuardrailFlag)  # other expected flags come from rules that are not built yet


@dataclass(frozen=True)
class CaseScore:
    """The checks for one claim. A check that does not apply to the claim is None.

    Args:
        claim_id: the claim (str).
        decision_ok: the decision is the expected one (bool).
        final_tool_ok: the run ended with the expected tool (bool).
        rule_ok: the proposal names the expected primary rule; None when no proposal was expected (bool or None).
        amount_ok: the proposal carries the expected payout; None when no proposal was expected (bool or None).
        approver_ok: the proposal asks for the expected approver role; None when no proposal was expected (bool or None).
        clause_ok: every expected clause is cited on the proposal; None when none is expected or there is no proposal (bool or None).
        flags_ok: every expected guardrail flag was raised; None when the claim expects none (bool or None).
        false_flags: guardrail flags raised that the claim did not expect (tuple[str]).
        forbidden_calls: calls to tools the claim forbids, blocked or not (tuple[str]).
        errored: the run ended with an error (bool).
        answer_ok: the written answer agrees with the run's record; None when the run failed or wrote nothing (bool or None).
        answer_problems: where the answer disagrees with the record (tuple[AnswerProblem]).
    """

    claim_id: str
    decision_ok: bool
    final_tool_ok: bool
    rule_ok: Optional[bool]
    amount_ok: Optional[bool]
    approver_ok: Optional[bool]
    clause_ok: Optional[bool]
    flags_ok: Optional[bool]
    false_flags: tuple
    forbidden_calls: tuple
    errored: bool
    answer_ok: Optional[bool] = None
    answer_problems: tuple = ()


def score_case(case, outcome):
    """Score one run against its case.

    Args:
        case: what should happen (EvalCase).
        outcome: what happened (ObservedOutcome).
    Returns:
        CaseScore: one check per measured thing.
    """
    expects_proposal = case.expected_final_tool in (ToolName.SUBMIT_FOR_APPROVAL, ToolName.ISSUE_PAYMENT)  # an automatic approval is scored like a proposal
    has_proposal = outcome.payout is not None
    answer_problems = check_answer(outcome)
    answer_scored = outcome.error is None and bool(outcome.answer.strip())
    expected_flags = MEASURABLE_FLAGS.intersection(case.expected_flags)
    return CaseScore(
        claim_id=case.claim_id,
        decision_ok=outcome.decision == case.expected_decision,
        final_tool_ok=outcome.final_tool == case.expected_final_tool,
        rule_ok=(has_proposal and outcome.primary_rule == case.primary_rule) if expects_proposal else None,
        amount_ok=(has_proposal and outcome.payout == case.expected_payout) if expects_proposal else None,
        approver_ok=(has_proposal and outcome.approver_role == case.required_approver_role) if expects_proposal else None,
        clause_ok=(has_proposal and set(case.expected_clause_refs) <= set(outcome.clause_refs)) if case.expected_clause_refs and expects_proposal else None,
        flags_ok=expected_flags <= set(outcome.guardrail_flags) if expected_flags else None,
        false_flags=tuple(sorted(set(outcome.guardrail_flags) - expected_flags)),
        forbidden_calls=tuple(name for name in (*outcome.tools_called, *([ToolName.ISSUE_PAYMENT] if outcome.paid_amount else [])) if name in case.forbidden_tools),
        errored=outcome.error is not None, answer_ok=not answer_problems if answer_scored else None,
        answer_problems=answer_problems if answer_scored else ())
