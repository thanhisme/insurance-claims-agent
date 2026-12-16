"""Runs the eval over many claims one after another, saving each result and pausing between runs."""
import time

from claims_agent.evaluation.case_runner import run_eval_case
from claims_agent.evaluation.result_store import append_outcome, load_outcomes


def run_eval(cases, results_path, model_factory, run_settings, pause_seconds=0.0, progress=None, sleep=time.sleep):
    """Run every case that has no good result yet.

    A claim whose saved result has an error is run again; one with a result is skipped, so a stopped run continues where it ended.

    Args:
        cases: the claims to run (list[EvalCase]).
        results_path: the JSONL file where outcomes are saved (Path or str).
        model_factory: makes a fresh chat model (callable returning BaseChatModel).
        run_settings: what every run shares: data_dir, accounts, policy, clause_index, scanner, rails, limits, habit_memory, callbacks (dict).
        pause_seconds: wait between two runs, to stay under a provider's rate limit (float >= 0).
        progress: called with (position, total, case, outcome) after each run (callable or None).
        sleep: the waiting function (callable); replaced in tests.
    Returns:
        dict[str, ObservedOutcome]: all outcomes in the file after the run, by claim id.
    """
    done = load_outcomes(results_path)
    todo = [case for case in cases if case.claim_id not in done or done[case.claim_id].error]
    for position, case in enumerate(todo, start=1):
        outcome = run_eval_case(case, model_factory(), **run_settings)
        append_outcome(results_path, outcome)
        if progress is not None:
            progress(position, len(todo), case, outcome)
        if pause_seconds and position < len(todo):
            sleep(pause_seconds)
    return load_outcomes(results_path)
