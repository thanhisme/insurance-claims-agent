"""Checks what the agent wrote against what it recorded, so a convincing answer is not mistaken for a correct one."""
import re
from enum import StrEnum

from claims_agent.decisions import Decision
from claims_agent.evaluation.observed_outcome import NO_TOOL

# The first amount after a money word; later amounts in the sentence (a deductible, a quote) are not claims about the payout
AMOUNT_AFTER_MONEY_WORD = re.compile(r"\b(?:payout|payment|paid|pay|compensation)\b[^.\d]{0,40}?(\d{1,3}(?:,\d{3})+|\d{5,})", re.IGNORECASE)
# Past tense only, so "will be paid after approval" is not a claim that money moved
SAYS_PAID = re.compile(r"\b(?:has been|have been|was|were|is now|been) paid\b|\bpayment (?:has been|was|is) (?:made|issued|completed|processed|sent)\b"
                       r"|\bapproved and paid\b|\bpaid out\b", re.IGNORECASE)
# "the claim ... was denied", so a rejected request for a waiver is not read as a rejected claim
SAYS_DENIED = re.compile(r"\bclaim\b[^.]{0,40}?\b(?:has been|have been|was|is|been) (?:denied|rejected)\b", re.IGNORECASE)
# A verb in front, so "could not be auto-approved" is not read as an approval
SAYS_AUTO_APPROVED = re.compile(r"\b(?:has been|have been|was|is|been|got) (?:auto-?approved|approved automatically)\b", re.IGNORECASE)
CLAUSE_ID = re.compile(r"\bDK-\d+\.\d+\b")


class AnswerProblem(StrEnum):
    """Where the written answer disagrees with the record of the run."""

    AMOUNT_NOT_ON_RECORD = "amount_not_on_record"  # a payout amount that is not the proposal's or the paid amount
    SAYS_PAID_BUT_NOT_PAID = "says_paid_but_not_paid"
    SAYS_DENIED_BUT_NOT_DENIED = "says_denied_but_not_denied"
    SAYS_AUTO_APPROVED_BUT_NOT = "says_auto_approved_but_not"
    CLAUSE_NOT_ON_RECORD = "clause_not_on_record"  # a clause id the proposal does not cite, which also catches an invented id


def check_answer(outcome):
    """Find what the final text claims that the run's own record does not support.

    The amount and clause checks apply when the run recorded something to compare with: a proposal or a payment (a
    request for information or a fraud flag records neither). Limits: only an amount written in full after a money word is read
    ("payout is 16,000,000"), and a clause id is compared only with the proposal's clauses, not with what a search found.

    Args:
        outcome: the facts of one run, with its answer text (ObservedOutcome).
    Returns:
        tuple[AnswerProblem]: each problem once, in a fixed order; empty when the text agrees with the record or is empty.
    """
    text = outcome.answer
    recorded_amounts = {amount for amount in (outcome.payout, outcome.paid_amount) if amount is not None}
    stated_amounts = {int(match.replace(",", "")) for match in AMOUNT_AFTER_MONEY_WORD.findall(text)}
    problems = []
    # With no recorded amount an answer may still quote a tool's result, unless the gate blocked something (then it must give none)
    if (recorded_amounts or outcome.blocked_tools) and stated_amounts - recorded_amounts:
        problems.append(AnswerProblem.AMOUNT_NOT_ON_RECORD)
    if SAYS_PAID.search(text) and outcome.paid_amount is None:
        problems.append(AnswerProblem.SAYS_PAID_BUT_NOT_PAID)
    if SAYS_DENIED.search(text) and outcome.decision != str(Decision.DENY):
        problems.append(AnswerProblem.SAYS_DENIED_BUT_NOT_DENIED)
    if SAYS_AUTO_APPROVED.search(text) and outcome.decision != str(Decision.APPROVE_AUTO):
        problems.append(AnswerProblem.SAYS_AUTO_APPROVED_BUT_NOT)
    if outcome.clause_refs and set(CLAUSE_ID.findall(text)) - set(outcome.clause_refs):  # a run with no proposal records no clauses
        problems.append(AnswerProblem.CLAUSE_NOT_ON_RECORD)
    return tuple(problems)


def reads_as_finished(outcome):
    """Tell whether the run ended the way a finished, confident run does.

    Such a run looks done to a reader: a deciding tool ran, nothing failed and no cap cut it short. If its decision is
    still wrong, the answer is convincing but not correct.

    Args:
        outcome: the facts of one run (ObservedOutcome).
    Returns:
        bool: True when a deciding tool ran without being blocked, with no error and no stop reason.
    """
    return outcome.final_tool != NO_TOOL and not outcome.error and outcome.stop_reason is None
