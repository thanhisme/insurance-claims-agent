"""Test helpers: read the sample CSV tables and the eval gate cases (never the golden set)."""
import csv
from pathlib import Path

from claims_agent.claims.approval_queue import ApprovalRequest
from claims_agent.claims.in_memory_approval_queue import InMemoryApprovalQueue
from claims_agent.claims.review_decision import ReviewDecision, ReviewOutcome
from claims_agent.gate.claim_directory import ClaimScope

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def read_rows(path):
    """Read a CSV file into dict rows.

    Args:
        path: file to read (Path).
    Returns:
        list[dict[str, str]]: one dict per row.
    """
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_eval_gate_cases():
    """Read the eval gate cases, the only gate ground truth used while developing.

    Returns:
        list[dict[str, str]]: rows of data/eval/eval_gate_cases.csv.
    """
    return read_rows(DATA_DIR / "eval" / "eval_gate_cases.csv")


class CsvClaimDirectory:
    """ClaimDirectory backed by data/csv/claims.csv, for tests."""

    def __init__(self):
        self.claims = {row["claim_id"]: row for row in read_rows(DATA_DIR / "csv" / "claims.csv")}
        self.policies = {row["policy_id"]: row for row in read_rows(DATA_DIR / "csv" / "policies.csv")}
        self.customers = {row["customer_id"]: row for row in read_rows(DATA_DIR / "csv" / "customers.csv")}

    def get_scope(self, claim_id):
        """Return the assignment and fraud flag of a claim.

        Args:
            claim_id: for example "CL-1002" (str).
        Returns:
            ClaimScope: assignment (None if empty) and fraud flag.
        Raises:
            KeyError: if the claim does not exist.
        """
        row = self.claims[claim_id]
        return ClaimScope(assigned_to=row["assigned_adjuster_id"] or None, fraud_flag=row["fraud_flag"] == "1")

    def customer_of_claim(self, claim_id):
        """Return the customer record that owns a claim's policy.

        Args:
            claim_id: for example "CL-1001" (str).
        Returns:
            dict[str, str]: the customers.csv row.
        """
        return self.customers[self.policies[self.claims[claim_id]["policy_id"]]["customer_id"]]


def approvals_with(claim_id, approver_role, amount):
    """Build an approval store in which a person has approved a payment.

    Args:
        claim_id: the claim that was approved (str).
        approver_role: role of the person who approved (Role).
        amount: the approved amount in VND (int >= 0).
    Returns:
        InMemoryApprovalQueue: holding one stored, approved decision.
    """
    queue = InMemoryApprovalQueue()
    queue.submit(ApprovalRequest(claim_id, "NEEDS_ADJUSTER", amount, "junior", "R12b", (), "test", "A01", "2026-12-16T10:00:00"))
    queue.resolve(claim_id, ReviewDecision(claim_id, ReviewOutcome.APPROVED, "REVIEWER", approver_role, amount, amount, "",
                                           "2026-12-16T10:05:00"))
    return queue
