"""The clauses a proposal cites: those the system can prove it relied on, plus those the model found and checked."""
from claims_agent.decisions import ApprovalDecision
from claims_agent.claims.policy_clauses import PAYOUT_FORMULA_CLAUSE


def clauses_for_proposal(policy, decision, primary_rule, payout_result, model_refs, other_rules=()):
    """Work out the clause ids to put on a proposal.

    The system adds the clauses of the rule that decided, of every payout rule that fired, and the payout formula when
    money is proposed; the model adds what it found by searching. Ids that are not clauses are refused, so a proposal
    never cites a clause that does not exist.

    Args:
        policy: the clauses and rule links (PolicyClauses).
        decision: what is proposed (ApprovalDecision).
        primary_rule: the rule the model says decided the outcome, for example "R12b" (str).
        payout_result: the computed payout of the claim (PayoutResult).
        model_refs: clause ids the model cited (iterable[str]).
        other_rules: further rules that were violated, whose clauses are cited too (iterable[str]).
    Returns:
        tuple[str]: clause ids without repeats, in order of the clause table.
    Raises:
        ValueError: if a model reference is not a clause; the message lists the unknown ids.
    """
    unknown = policy.unknown_ids(model_refs)
    if unknown:
        raise ValueError(f"Not policy clauses: {', '.join(unknown)}. Use search_policy to find the right clause ids.")
    refs = set(model_refs) | set(policy.refs_for_rule(primary_rule))
    for rule in (*other_rules, *payout_result.rules_fired):
        refs |= set(policy.refs_for_rule(rule))
    if decision != ApprovalDecision.DENY:
        refs.add(PAYOUT_FORMULA_CLAUSE)
    order = {clause.clause_id: i for i, clause in enumerate(policy.all())}
    return tuple(sorted(refs & order.keys(), key=order.__getitem__))
