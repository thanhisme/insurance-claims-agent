"""What a proposal may rest on: the rules that reject a claim or leave nothing to pay decide the proposal, not the model."""
from dataclasses import dataclass
from typing import Optional

from langchain_core.tools import ToolException

from claims_agent.claims.payout import PayoutResult, calculate_payout as compute_payout
from claims_agent.decisions import ApprovalDecision, Decision

NOTHING_PAYABLE = PayoutResult(0, False, 0, ())  # stands in for the payout of a claim that was rejected before any money was worked out
MUST_DENY_MESSAGE = "Rules {rules} reject this claim, so it cannot be sent as {decision}. Submit it with decision DENY."
ASK_CUSTOMER_MESSAGE = "Required information is missing ({fields}). Do not submit a proposal; ask the customer with request_more_info."
NOTHING_LEFT_MESSAGE = "Rule {rule} leaves nothing to pay, so it cannot be sent as {decision}. Submit it with decision DENY."
NO_REASON_TO_DENY_MESSAGE = "No rule rejects this claim and the payout is not zero, so it cannot be a DENY. Compute the payout and submit NEEDS_ADJUSTER or NEEDS_MANAGER."


@dataclass(frozen=True)
class ProposalBasis:
    """What the proposal is built on.

    Args:
        payout_result: the computed payout (PayoutResult); a zero result when the claim was rejected before the payout was worked out.
        primary_rule: the rule that decided, set by code when a rule rejects the claim; None when the model's choice stands (str or None).
        other_rules: further violated rules whose clauses are also cited (tuple[str]).
    """

    payout_result: PayoutResult
    primary_rule: Optional[str] = None
    other_rules: tuple = ()


def proposal_basis(repository, claim_id, decision, validity_checker=None):
    """Check that the decision the model chose is one the rules allow, and work out the payout.

    Args:
        repository: source of the claim's facts and payout inputs (ClaimRepository).
        claim_id: the claim, for example "CL-1002" (str).
        decision: what the model wants to propose (ApprovalDecision).
        validity_checker: applies the validity rules (ValidityChecker or None). None skips them and every DENY is allowed.
    Returns:
        ProposalBasis: the payout and, when a rule rejects the claim, that rule as the main one.
    Raises:
        ToolException: if the decision contradicts the rules (a rejection sent as an approval, an approval sent as a rejection,
            or a claim that must go back to the customer first); the message says what to do instead.
        KeyError: if the claim, its policy or its coverage does not exist.
    """
    verdict = validity_checker.check(repository.get_claim_facts(claim_id)) if validity_checker is not None else None
    if verdict is not None and verdict.outcome == Decision.REQUEST_INFO:
        raise ToolException(ASK_CUSTOMER_MESSAGE.format(fields=", ".join(verdict.missing_fields)))
    if verdict is not None and verdict.outcome == Decision.DENY:
        if decision != ApprovalDecision.DENY:
            raise ToolException(MUST_DENY_MESSAGE.format(rules=", ".join(str(rule) for rule in verdict.violated), decision=decision))
        return ProposalBasis(NOTHING_PAYABLE, str(verdict.primary_rule), tuple(str(rule) for rule in verdict.violated[1:]))
    result = compute_payout(repository.get_payout_inputs(claim_id))
    if result.denied_by is not None:
        if decision != ApprovalDecision.DENY:
            raise ToolException(NOTHING_LEFT_MESSAGE.format(rule=result.denied_by, decision=decision))
        return ProposalBasis(result, str(result.denied_by))
    if decision == ApprovalDecision.DENY and verdict is not None:
        raise ToolException(NO_REASON_TO_DENY_MESSAGE)
    return ProposalBasis(result)
