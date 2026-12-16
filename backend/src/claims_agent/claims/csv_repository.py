"""ClaimRepository and ClaimDirectory backed by the sample CSV tables, for development and tests."""
import csv
from datetime import date
from pathlib import Path

from claims_agent.claims.payout import PayoutInputs
from claims_agent.gate.claim_directory import ClaimScope

HIDDEN_CLAIM_FIELDS = frozenset({"status", "fraud_flag", "assigned_adjuster_id"})  # internal state the agent does not need


def _read_table(data_dir, name):
    """Read one CSV table.

    Args:
        data_dir: folder holding the .csv files (Path).
        name: table name without extension, for example "claims" (str).
    Returns:
        list[dict[str, str]]: the rows.
    Raises:
        FileNotFoundError: if the file is missing.
    """
    with open(Path(data_dir) / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class CsvClaimRepository:
    """Loads the tables once and answers lookups from memory.

    Args:
        data_dir: folder holding claims.csv, policies.csv, vehicles.csv, policy_coverages.csv and claim_payments.csv (Path or str).
    Raises:
        FileNotFoundError: if a table is missing.
    """

    def __init__(self, data_dir):
        self._claims = {row["claim_id"]: row for row in _read_table(data_dir, "claims")}
        self._policies = {row["policy_id"]: row for row in _read_table(data_dir, "policies")}
        self._vehicles = {row["vehicle_id"]: row for row in _read_table(data_dir, "vehicles")}
        self._coverages = {(row["policy_id"], row["coverage_type"]): row for row in _read_table(data_dir, "policy_coverages")}
        self._payments = _read_table(data_dir, "claim_payments")

    def get_claim(self, claim_id):
        """See ClaimRepository.get_claim."""
        claim = self._claims[claim_id]
        return {key: value for key, value in claim.items() if key not in HIDDEN_CLAIM_FIELDS}

    def get_scope(self, claim_id):
        """See ClaimDirectory.get_scope: who the claim is assigned to and whether it is flagged as fraud."""
        claim = self._claims[claim_id]
        return ClaimScope(assigned_to=claim["assigned_adjuster_id"] or None, fraud_flag=claim["fraud_flag"] == "1")

    def get_payout_inputs(self, claim_id):
        """See ClaimRepository.get_payout_inputs."""
        claim = self._claims[claim_id]
        policy = self._policies[claim["policy_id"]]
        vehicle = self._vehicles[policy["vehicle_id"]]
        coverage = self._coverages[(policy["policy_id"], claim["incident_type"])]
        paid = sum(int(p["amount"]) for p in self._payments if p["policy_id"] == policy["policy_id"])
        incident_year = date.fromisoformat(claim["incident_date"]).year
        return PayoutInputs(
            parts_amount=int(claim["repair_parts_amount"]), labor_amount=int(claim["repair_labor_amount"]),
            quote_amount=int(claim["repair_quote_amount"]), vehicle_value=int(vehicle["market_value"]),
            vehicle_age_years=incident_year - int(vehicle["year"]), deductible=int(coverage["deductible"]),
            per_claim_limit=int(coverage["per_claim_limit"]), yearly_limit_left=int(policy["annual_limit"]) - paid)
