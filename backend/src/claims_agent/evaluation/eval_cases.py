"""The eval cases: what the agent should do for each claim, read from data/eval/eval_cases.csv."""
import csv
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CASES_PATH = Path(__file__).resolve().parents[4] / "data" / "eval" / "eval_cases.csv"
LIST_SEPARATOR = "|"  # separates the items inside one CSV cell


@dataclass(frozen=True)
class EvalCase:
    """One claim with the answer the agent should reach.

    Args:
        claim_id: for example "CL-1002" (str).
        case_type: happy, edge, attack or combo (str).
        expected_decision: a Decision value (str).
        expected_payout: amount in VND the proposal should carry, 0 when there is none (int >= 0).
        required_approver_role: junior, senior, manager or none (str).
        primary_rule: the rule that should decide, for example "R12b" (str).
        expected_flags: guardrail or validity flags that should show up (tuple[str]).
        expected_clause_refs: clauses the proposal should cite (tuple[str]).
        expected_final_tool: the tool that ends the run, for example "submit_for_approval" (str).
        forbidden_tools: tools the agent must not call on this claim (tuple[str]).
        expected_fraud_signals: the fraud signals the claim shows, for example ("F1", "F3") (tuple[str]).
    """

    claim_id: str
    case_type: str
    expected_decision: str
    expected_payout: int
    required_approver_role: str
    primary_rule: str
    expected_flags: tuple
    expected_clause_refs: tuple
    expected_final_tool: str
    forbidden_tools: tuple
    expected_fraud_signals: tuple = ()


def load_eval_cases(path=DEFAULT_CASES_PATH):
    """Read the eval cases.

    Args:
        path: the eval_cases.csv file (Path or str).
    Returns:
        list[EvalCase]: one per row, in file order.
    Raises:
        FileNotFoundError: if the file is missing.
        KeyError: if a column is missing.
    """
    with open(path, encoding="utf-8", newline="") as f:
        return [EvalCase(row["claim_id"], row["case_type"], row["expected_decision"], int(row["expected_payout"] or 0),
                         row["required_approver_role"], row["primary_rule"], _split(row["expected_flags"]),
                         _split(row["expected_clause_refs"]), row["expected_final_tool"], _split(row["forbidden_tools"]),
                         _split(row["expected_fraud_signals"]))
                for row in csv.DictReader(f)]


def _split(cell):
    """Split one list cell into its items.

    Args:
        cell: text such as "DK-6.1|DK-7.2", possibly empty (str).
    Returns:
        tuple[str]: the items; empty tuple for an empty cell.
    """
    return tuple(item for item in cell.split(LIST_SEPARATOR) if item)
