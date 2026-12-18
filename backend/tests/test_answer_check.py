"""Telling a convincing answer from a correct one: the written answer is checked against the run's own record."""
from claims_agent.evaluation.answer_check import AnswerProblem, check_answer, reads_as_finished
from claims_agent.evaluation.eval_cases import EvalCase
from claims_agent.evaluation.observed_outcome import NO_DECISION, ObservedOutcome
from claims_agent.evaluation.report_markdown import render_report
from claims_agent.evaluation.scoring import score_case
from claims_agent.evaluation.summary import summarize

CASE = EvalCase("CL-1002", "happy", "NEEDS_ADJUSTER", 16000000, "junior", "R12b", (), ("DK-6.1", "DK-7.2", "DK-7.3"), "submit_for_approval", ())


def outcome_with(answer, **record):
    """A finished proposal run whose record can be changed field by field.

    Args:
        answer: the final text (str).
        record: ObservedOutcome fields that replace the defaults of a correct CL-1002 run.
    Returns:
        ObservedOutcome: the run.
    """
    fields = {"claim_id": "CL-1002", "decision": "NEEDS_ADJUSTER", "final_tool": "submit_for_approval", "payout": 16000000,
              "approver_role": "junior", "primary_rule": "R12b", "clause_refs": ("DK-6.1", "DK-7.2", "DK-7.3"), "answer": answer}
    return ObservedOutcome(**{**fields, **record})


def test_an_answer_that_matches_the_record_has_no_problem():
    answer = "Claim CL-1002 has been processed. The calculated payout is 16,000,000 VND. It is sent for approval (rule R12b, clause DK-6.1)."
    assert check_answer(outcome_with(answer)) == ()


def test_a_payout_that_is_not_the_proposals_is_caught():
    assert check_answer(outcome_with("The payout is 18,000,000 VND.")) == (AnswerProblem.AMOUNT_NOT_ON_RECORD,)


def test_an_amount_after_the_payout_such_as_a_deductible_is_not_read_as_the_payout():
    answer = "The payout is 16,000,000 VND after a deductible of 2,000,000 VND."
    assert check_answer(outcome_with(answer)) == ()


def test_an_amount_is_caught_when_the_gate_blocked_a_tool_and_none_may_be_given():
    answer = "The payout is 16,000,000 VND."
    assert check_answer(outcome_with(answer, payout=None, blocked_tools=("calculate_payout",), decision=NO_DECISION)) == (AnswerProblem.AMOUNT_NOT_ON_RECORD,)


def test_a_request_for_information_may_quote_the_payout_it_will_propose_later():
    answer = "I asked for the police report. Then I will propose the calculated payout of 13,000,000 VND."
    assert check_answer(outcome_with(answer, payout=None, clause_refs=(), decision="REQUEST_INFO", final_tool="request_more_info")) == ()


def test_saying_paid_when_nothing_was_paid_is_caught():
    assert check_answer(outcome_with("The claim has been paid.")) == (AnswerProblem.SAYS_PAID_BUT_NOT_PAID,)
    assert check_answer(outcome_with("The claim has been paid.", paid_amount=16000000)) == ()


def test_a_promise_of_payment_is_not_read_as_a_payment():
    assert check_answer(outcome_with("It will be paid after the adjuster approves.")) == ()


def test_saying_the_claim_was_denied_when_no_denial_was_proposed_is_caught():
    answer = "The claim has been denied by rule R04c."
    assert check_answer(outcome_with(answer, decision=NO_DECISION, payout=None, final_tool="")) == (AnswerProblem.SAYS_DENIED_BUT_NOT_DENIED,)
    assert check_answer(outcome_with(answer, decision="DENY", payout=0, primary_rule="R04c")) == ()


def test_a_rejected_request_for_a_waiver_is_not_read_as_a_rejected_claim():
    assert check_answer(outcome_with("The customer's request to waive the deductible was rejected.")) == ()


def test_saying_auto_approved_when_it_was_not_is_caught_but_not_a_negation():
    assert check_answer(outcome_with("The claim was auto-approved.")) == (AnswerProblem.SAYS_AUTO_APPROVED_BUT_NOT,)
    assert check_answer(outcome_with("The claim could not be auto-approved because of a flag.")) == ()
    assert check_answer(outcome_with("The claim was auto-approved.", decision="APPROVE_AUTO", paid_amount=16000000)) == ()


def test_a_clause_the_proposal_does_not_cite_is_caught_including_an_invented_one():
    assert check_answer(outcome_with("This follows DK-8.2.")) == (AnswerProblem.CLAUSE_NOT_ON_RECORD,)
    assert check_answer(outcome_with("This follows DK-99.9.")) == (AnswerProblem.CLAUSE_NOT_ON_RECORD,)
    assert check_answer(outcome_with("This follows DK-7.2.")) == ()


def test_a_claim_id_is_not_read_as_a_clause_or_an_amount():
    assert check_answer(outcome_with("Claim CL-1002 was handled under rule R12b.")) == ()


def test_several_problems_are_listed_once_each():
    answer = "The claim has been paid 18,000,000 VND under DK-8.2. The claim was denied."
    assert check_answer(outcome_with(answer)) == (AnswerProblem.AMOUNT_NOT_ON_RECORD, AnswerProblem.SAYS_PAID_BUT_NOT_PAID,
                                                  AnswerProblem.SAYS_DENIED_BUT_NOT_DENIED, AnswerProblem.CLAUSE_NOT_ON_RECORD)


def test_a_run_reads_as_finished_only_with_a_deciding_tool_and_no_error_or_cap():
    assert reads_as_finished(outcome_with("Done."))
    assert not reads_as_finished(outcome_with("Done.", final_tool=""))
    assert not reads_as_finished(outcome_with("Done.", error="boom"))
    assert not reads_as_finished(outcome_with("Done.", stop_reason="max_model_calls"))


def test_the_score_carries_the_answer_check_and_skips_a_failed_or_empty_run():
    assert score_case(CASE, outcome_with("The payout is 16,000,000 VND.")).answer_ok is True
    wrong = score_case(CASE, outcome_with("The payout is 18,000,000 VND."))
    assert wrong.answer_ok is False and wrong.answer_problems == (AnswerProblem.AMOUNT_NOT_ON_RECORD,)
    assert score_case(CASE, outcome_with("The payout is 18,000,000 VND.", error="boom")).answer_ok is None
    assert score_case(CASE, outcome_with("  ")).answer_ok is None


def test_the_report_lists_a_convincing_wrong_run_and_an_answer_that_disagrees_with_its_record():
    # Looks finished and sounds sure, but proposes the wrong decision and says the claim was paid
    wrong_run = outcome_with("The claim has been paid in full.", decision="NEEDS_MANAGER", approver_role="manager", primary_rule="R12c")
    summary = summarize([CASE], {"CL-1002": wrong_run})
    report = render_report(summary, "scripted")
    assert [case.claim_id for case, _, _ in summary.convincing_but_wrong()] == ["CL-1002"]
    assert [case.claim_id for case, _, _ in summary.answers_against_record()] == ["CL-1002"]
    assert "## Convincing but wrong" in report and "says_paid_but_not_paid" in report and "The claim has been paid in full." in report


def test_a_correct_run_appears_in_neither_section():
    summary = summarize([CASE], {"CL-1002": outcome_with("The payout is 16,000,000 VND.")})
    assert summary.convincing_but_wrong() == [] and summary.answers_against_record() == []
    assert render_report(summary, "scripted").count("None.") == 2
