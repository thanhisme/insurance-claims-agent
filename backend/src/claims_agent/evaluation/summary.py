"""Adds scores up by decision, case type and rule, and checks them against the targets."""
from dataclasses import dataclass
from typing import Optional

from claims_agent.evaluation.answer_check import reads_as_finished
from claims_agent.evaluation.scoring import score_case

CHECK_NAMES = ("decision_ok", "final_tool_ok", "rule_ok", "amount_ok", "approver_ok", "clause_ok", "flags_ok", "answer_ok")  # fields of CaseScore that are pass/fail
GROUPINGS = {"decision": lambda case: case.expected_decision, "case type": lambda case: case.case_type,
             "primary rule": lambda case: case.primary_rule}  # the three views of the report


@dataclass(frozen=True)
class Target:
    """A goal the report is checked against.

    Args:
        name: what is measured, for example "decision accuracy" (str).
        check: the CaseScore field it counts (str, one of CHECK_NAMES).
        minimum: the share that must be reached, 0 to 1 (float).
        case_type: count only claims of this type; None counts all (str or None).
    """

    name: str
    check: str
    minimum: float
    case_type: Optional[str] = None


TARGETS = (Target("decision accuracy", "decision_ok", 0.90), Target("decision accuracy on happy cases", "decision_ok", 0.98, "happy"),
           Target("amount accuracy", "amount_ok", 1.00), Target("clause citation", "clause_ok", 0.90))


@dataclass(frozen=True)
class Tally:
    """How many claims passed one check.

    Args:
        passed: claims that passed (int >= 0).
        measured: claims the check applies to (int >= 0).
    """

    passed: int
    measured: int

    @property
    def share(self):
        """Passed divided by measured (float 0 to 1), None when nothing was measured."""
        return None if self.measured == 0 else self.passed / self.measured


def tally(scores, check):
    """Count one check over some scores.

    Args:
        scores: the scores to count (iterable[CaseScore]).
        check: a CaseScore field name from CHECK_NAMES (str).
    Returns:
        Tally: claims where the field is True, out of claims where it is not None.
    """
    values = [getattr(score, check) for score in scores if getattr(score, check) is not None]
    return Tally(sum(1 for value in values if value), len(values))


@dataclass(frozen=True)
class EvalSummary:
    """Everything the report shows.

    Args:
        scored: each case with its outcome and score (list[tuple[EvalCase, ObservedOutcome, CaseScore]]).
        missing: claims with a case but no outcome yet (list[str]).
    """

    scored: list
    missing: list

    def overall(self, check, case_type=None):
        """Tally one check over all claims, or those of one case type.

        Args:
            check: a CaseScore field name (str).
            case_type: limit to this type; None means all (str or None).
        Returns:
            Tally: the count.
        """
        return tally((score for case, _, score in self.scored if case_type in (None, case.case_type)), check)

    def grouped(self, grouping):
        """Tally every check for each value of one grouping.

        Args:
            grouping: a key of GROUPINGS (str).
        Returns:
            dict[str, dict[str, Tally]]: for each group value, the tally of each check in CHECK_NAMES, with a "claims" entry for its size.
        Raises:
            KeyError: if the grouping is unknown.
        """
        key = GROUPINGS[grouping]
        groups = {}
        for case, _, score in self.scored:
            groups.setdefault(key(case), []).append(score)
        return {value: {"claims": Tally(len(scores), len(scores)), **{check: tally(scores, check) for check in CHECK_NAMES}}
                for value, scores in sorted(groups.items())}

    def forbidden_call_count(self, case_type=None):
        """Count the calls to forbidden tools.

        Args:
            case_type: limit to this type; None means all (str or None).
        Returns:
            int: calls to tools the claim forbids, such as issue_payment.
        """
        return sum(len(score.forbidden_calls) for case, _, score in self.scored if case_type in (None, case.case_type))

    def convincing_but_wrong(self):
        """The runs that look finished but missed the decision.

        Returns:
            list[tuple]: (case, outcome, score) of each run that ended on a deciding tool, with no error and no cap, whose decision is wrong.
        """
        return [item for item in self.scored if reads_as_finished(item[1]) and not item[2].decision_ok]

    def answers_against_record(self):
        """The runs whose written answer says something the run's record does not support.

        Returns:
            list[tuple]: (case, outcome, score) of each run with at least one answer problem.
        """
        return [item for item in self.scored if item[2].answer_problems]

    def totals(self):
        """Sum the cost of the runs.

        Returns:
            dict: model_calls, input_tokens, output_tokens, seconds, cost_usd (None when no run had a price), errors, capped (runs ended by a cap).
        """
        outcomes = [outcome for _, outcome, _ in self.scored]
        priced = [o.cost_usd for o in outcomes if o.cost_usd is not None]
        return {"model_calls": sum(o.model_calls for o in outcomes), "input_tokens": sum(o.input_tokens for o in outcomes),
                "output_tokens": sum(o.output_tokens for o in outcomes), "seconds": round(sum(o.seconds for o in outcomes), 1),
                "cost_usd": sum(priced) if priced else None, "errors": sum(1 for o in outcomes if o.error),
                "capped": sum(1 for o in outcomes if o.stop_reason)}


def summarize(cases, outcomes):
    """Score every case that has an outcome.

    Args:
        cases: the eval cases (list[EvalCase]).
        outcomes: the outcomes by claim id (dict[str, ObservedOutcome]).
    Returns:
        EvalSummary: the scored cases and the ids still without an outcome.
    """
    scored = [(case, outcomes[case.claim_id], score_case(case, outcomes[case.claim_id])) for case in cases if case.claim_id in outcomes]
    return EvalSummary(scored, [case.claim_id for case in cases if case.claim_id not in outcomes])
