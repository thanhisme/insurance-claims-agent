"""Command line of the eval: `python -m claims_agent.evaluation run|report`.

run    runs the agent on the eval claims and saves one result per claim (a stopped run continues when started again).
report scores the saved results and prints the report; it calls no model.
"""
import argparse
import os
import sys
from pathlib import Path

from claims_agent.accounts import load_accounts
from claims_agent.agent.run_limits import load_run_limits
from claims_agent.claims.policy_clauses import PolicyClauses
from claims_agent.config import Provider, load_llm_settings
from claims_agent.evaluation.eval_cases import DEFAULT_CASES_PATH, load_eval_cases
from claims_agent.evaluation.report_markdown import render_report
from claims_agent.evaluation.result_store import load_outcomes
from claims_agent.evaluation.run_eval import run_eval
from claims_agent.evaluation.summary import summarize
from claims_agent.guardrails.description_scan import load_scanner
from claims_agent.guardrails.nemo_rails import build_nemo_middleware, nemo_rails_enabled
from claims_agent.llm.factory import build_chat_model
from claims_agent.memory.build_habit_memory import build_habit_memory
from claims_agent.memory.settings import MemoryBackend, MemorySettings
from claims_agent.observability import build_trace_callbacks
from claims_agent.rag.clause_search import build_clause_search
from claims_agent.rag.settings import load_embedding_settings

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[4] / "data" / "csv"
RESULTS_DIR = Path(__file__).resolve().parents[4] / "data" / "cache" / "eval_runs"  # ignored by git
FREE_TIER_PAUSE_SECONDS = 25.0  # Gemini's free tier allows 15 requests a minute; one claim makes 3 to 5 calls
EXIT_REFUSED = 2


def results_path_for(settings):
    """Name the results file after the model, so runs of two models never mix.

    Args:
        settings: the chat model settings (LlmSettings).
    Returns:
        Path: where the outcomes of this model are saved.
    """
    return RESULTS_DIR / f"{settings.provider}-{settings.model}.jsonl".replace("/", "_")


def parse_arguments(argv):
    """Read the command line.

    Args:
        argv: the arguments after the program name (list[str]).
    Returns:
        argparse.Namespace: command, cases, data_dir, results, only, limit, pause, allow_paid, title.
    """
    parser = argparse.ArgumentParser(prog="python -m claims_agent.evaluation", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("command", choices=("run", "report"))
    parser.add_argument("--cases", default=str(DEFAULT_CASES_PATH), help="eval cases CSV (default: data/eval/eval_cases.csv)")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="folder with the sample CSV tables")
    parser.add_argument("--results", help="results JSONL file (default: one per model under data/cache/eval_runs)")
    parser.add_argument("--only", nargs="*", default=(), help="run only these claim ids")
    parser.add_argument("--limit", type=int, help="run at most this many claims not yet done")
    parser.add_argument("--pause", type=float, help="seconds to wait between claims (default: 25 for Gemini, 0 otherwise)")
    parser.add_argument("--allow-paid", action="store_true", help="allow a paid provider (Anthropic); without it a paid run is refused")
    parser.add_argument("--title", help="heading of the report (default: provider and model)")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the command.

    Args:
        argv: the arguments after the program name (list[str] or None). None means sys.argv[1:].
    Returns:
        int: 0 on success, 2 when a paid run was refused.
    """
    args = parse_arguments(sys.argv[1:] if argv is None else argv)
    settings = load_llm_settings()
    results_path = Path(args.results) if args.results else results_path_for(settings)
    cases = [case for case in load_eval_cases(args.cases) if not args.only or case.claim_id in args.only]
    if args.command == "report":
        print(render_report(summarize(cases, load_outcomes(results_path)), args.title or f"{settings.provider} {settings.model}"))
        return 0
    if settings.provider == Provider.ANTHROPIC and not args.allow_paid:
        print("Refused: the model provider is paid. Set CLAIMS_LLM_PROVIDER=gemini for the free tier, or pass --allow-paid.", file=sys.stderr)
        return EXIT_REFUSED
    done = load_outcomes(results_path)
    todo = [case for case in cases if case.claim_id not in done or done[case.claim_id].error]
    if args.limit is not None:
        todo = todo[:args.limit]
    policy = PolicyClauses(args.data_dir)
    memory_settings = MemorySettings(backend=MemoryBackend.LOCAL)  # Mem0 needs the database; the eval keeps habits in the process
    run_settings = {"data_dir": args.data_dir, "accounts": load_accounts(args.data_dir), "policy": policy,
                    "clause_index": build_clause_search(load_embedding_settings(), policy), "scanner": load_scanner(),
                    "rails": build_nemo_middleware() if nemo_rails_enabled() else None, "limits": load_run_limits(),
                    "habit_memory": build_habit_memory(memory_settings, args.data_dir), "callbacks": build_trace_callbacks(os.environ)}
    pause = args.pause if args.pause is not None else (FREE_TIER_PAUSE_SECONDS if settings.provider == Provider.GEMINI else 0.0)

    def show(position, total, case, outcome):
        """Print one line per finished claim."""
        print(f"[{position}/{total}] {case.claim_id}: expected {case.expected_decision}, got {outcome.decision}"
              f"{' ERROR ' + outcome.error if outcome.error else ''}", flush=True)

    run_eval(todo, results_path, lambda: build_chat_model(settings), run_settings, pause, show)
    print(f"Results are in {results_path}. Run `report` to score them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
