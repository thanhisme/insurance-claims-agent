"""Test helpers: read the sample CSV tables and the eval gate cases (never the golden set)."""
import csv
from pathlib import Path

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
