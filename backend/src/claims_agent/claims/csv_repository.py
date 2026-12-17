"""ClaimRepository, ClaimDirectory and ClaimWriter backed by the sample CSV tables, for development and tests."""
import csv
from datetime import date
from pathlib import Path

from claims_agent.claims.claim_overview import ClaimOverview, PastDecision
from claims_agent.claims.customer_claims import CustomerClaim, CustomerClaims
from claims_agent.claims.in_memory_fraud_flags import InMemoryFraudFlags
from claims_agent.claims.customer_profile import CustomerProfile, PastClaim, RECENT_CLAIMS_SHOWN
from claims_agent.claims.fraud_signals import FraudFacts, PAID_CLAIMS_WINDOW_DAYS
from claims_agent.claims.payout import PayoutInputs, is_total_loss
from claims_agent.claims.validity import ClaimFacts
from claims_agent.gate.claim_directory import ClaimScope

PAID_STATUS = "paid"  # only a paid claim counts toward F2
REJECTED_STATUS = "rejected"
FRAUD_REVIEW_STATUS = "fraud_review"
WITHDRAWN_STATUS = "withdrawn"  # a withdrawn claim does not make a later one a duplicate
SUBMITTED_STATUS = "submitted"  # claims in this status have not been handled yet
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


def _claim_number(claim_id):
    """The number inside a claim id, so an earlier claim can be told from a later one.

    Args:
        claim_id: for example "CL-1002" (str).
    Returns:
        int: 1002.
    """
    return int(claim_id.split("-")[1])


class CsvClaimRepository:
    """Loads the tables once and answers lookups from memory.

    Args:
        data_dir: folder holding claims.csv, policies.csv, vehicles.csv, policy_coverages.csv, claim_payments.csv, claim_decisions.csv and customers.csv (Path or str).
        fraud_flags: where flags added by the system are kept (FraudFlagStore); defaults to a store in memory.
    Raises:
        FileNotFoundError: if a table is missing.
    """

    def __init__(self, data_dir, fraud_flags=None):
        self._claims = {row["claim_id"]: row for row in _read_table(data_dir, "claims")}
        self._policies = {row["policy_id"]: row for row in _read_table(data_dir, "policies")}
        self._vehicles = {row["vehicle_id"]: row for row in _read_table(data_dir, "vehicles")}
        self._coverages = {(row["policy_id"], row["coverage_type"]): row for row in _read_table(data_dir, "policy_coverages")}
        self._payments = _read_table(data_dir, "claim_payments")
        self._decisions = _read_table(data_dir, "claim_decisions")
        self._customers = {row["customer_id"]: row for row in _read_table(data_dir, "customers")}
        self._fraud_flags = fraud_flags if fraud_flags is not None else InMemoryFraudFlags()  # the CSV files are never edited

    def get_claim(self, claim_id):
        """See ClaimRepository.get_claim."""
        claim = self._claims[claim_id]
        return {key: value for key, value in claim.items() if key not in HIDDEN_CLAIM_FIELDS}

    def list_submitted_claims(self):
        """See ClaimRepository.list_submitted_claims."""
        return [self.get_claim(claim_id) for claim_id, row in sorted(self._claims.items()) if row["status"] == SUBMITTED_STATUS]

    def get_customer_claims(self, customer_id):
        """See ClaimRepository.get_customer_claims."""
        customer = self._customers[customer_id]
        policy_ids = {policy_id for policy_id, policy in self._policies.items() if policy["customer_id"] == customer_id}
        paid = {p["claim_id"]: int(p["amount"]) for p in self._payments}
        own = sorted((c for c in self._claims.values() if c["policy_id"] in policy_ids),
                     key=lambda c: (c["incident_date"], c["claim_id"]), reverse=True)
        return CustomerClaims(customer["full_name"], tuple(
            CustomerClaim(c["claim_id"], c["incident_date"], c["reported_date"], c["incident_type"], paid.get(c["claim_id"]))
            for c in own))

    def claim_overviews(self):
        """See ClaimRepository.claim_overviews."""
        added = self._fraud_flags.flagged_ids()
        return [ClaimOverview(claim_id, row["status"], row["fraud_flag"] == "1" or claim_id in added,
                              row["assigned_adjuster_id"] or None, date.fromisoformat(row["reported_date"]))
                for claim_id, row in sorted(self._claims.items())]

    def past_decisions(self):
        """See ClaimRepository.past_decisions."""
        return [PastDecision(row["claim_id"], row["decided_by"], row["decision"], date.fromisoformat(row["decided_at"][:10]))
                for row in self._decisions]

    def get_scope(self, claim_id):
        """See ClaimDirectory.get_scope: who the claim is assigned to and whether it is flagged as fraud."""
        claim = self._claims[claim_id]
        flagged = claim["fraud_flag"] == "1" or self._fraud_flags.is_flagged(claim_id)
        return ClaimScope(assigned_to=claim["assigned_adjuster_id"] or None, fraud_flag=flagged)

    def set_fraud_flag(self, claim_id):
        """See ClaimWriter.set_fraud_flag."""
        if claim_id not in self._claims:
            raise KeyError(claim_id)
        self._fraud_flags.flag(claim_id)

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

    def get_claim_facts(self, claim_id):
        """See ClaimRepository.get_claim_facts."""
        claim = self._claims[claim_id]
        policy = self._policies[claim["policy_id"]]
        vehicle = self._vehicles[policy["vehicle_id"]]
        coverage = self._coverages.get((policy["policy_id"], claim["incident_type"]))
        terminated = policy["terminated_date"]
        return ClaimFacts(
            incident_type=claim["incident_type"], incident_date=date.fromisoformat(claim["incident_date"]),
            reported_date=date.fromisoformat(claim["reported_date"]), policy_start=date.fromisoformat(policy["start_date"]),
            policy_end=date.fromisoformat(policy["end_date"]), policy_status=policy["status"],
            terminated_date=date.fromisoformat(terminated) if terminated else None, risk_covered=coverage is not None,
            waiting_period_days=int(coverage["waiting_period_days"]) if coverage else 0,
            alcohol_involved=claim["driver_alcohol_involved"] == "1",
            license_valid_until=date.fromisoformat(claim["driver_license_valid_until"]), used_for=claim["vehicle_used_for"],
            registered_use=vehicle["registered_use"], description=claim["description"],
            police_report_number=claim["police_report_number"], third_party_involved=claim["third_party_involved"] == "1",
            earlier_claim_same_incident=any(
                other["policy_id"] == claim["policy_id"] and other["incident_date"] == claim["incident_date"]
                and other["incident_type"] == claim["incident_type"] and other["status"] != WITHDRAWN_STATUS
                and _claim_number(other["claim_id"]) < _claim_number(claim_id) for other in self._claims.values()))

    def get_fraud_facts(self, claim_id):
        """See ClaimRepository.get_fraud_facts."""
        claim = self._claims[claim_id]
        policy = self._policies[claim["policy_id"]]
        incident_date = date.fromisoformat(claim["incident_date"])
        paid_before = sum(
            1 for other in self._claims.values()
            if self._policies[other["policy_id"]]["customer_id"] == policy["customer_id"] and other["status"] == PAID_STATUS
            and 0 < (incident_date - date.fromisoformat(other["incident_date"])).days <= PAID_CLAIMS_WINDOW_DAYS)
        quote = int(claim["repair_quote_amount"])
        return FraudFacts(incident_type=claim["incident_type"], incident_date=incident_date,
                          policy_start=date.fromisoformat(policy["start_date"]), quote_amount=quote,
                          total_loss=is_total_loss(quote, int(self._vehicles[policy["vehicle_id"]]["market_value"])),
                          paid_claims_last_year=paid_before)

    def get_customer_profile(self, claim_id):
        """See ClaimRepository.get_customer_profile."""
        customer_id = self._policies[self._claims[claim_id]["policy_id"]]["customer_id"]
        customer = self._customers[customer_id]
        policy_ids = {policy_id for policy_id, policy in self._policies.items() if policy["customer_id"] == customer_id}
        others = sorted((c for c in self._claims.values() if c["policy_id"] in policy_ids and c["claim_id"] != claim_id),
                        key=lambda c: (c["incident_date"], c["claim_id"]), reverse=True)
        return CustomerProfile(
            full_name=customer["full_name"], phone=customer["phone"], national_id=customer["national_id"], city=customer["city"],
            customer_since=customer["customer_since"], total_claims=len(others),
            paid_claims=sum(c["status"] == PAID_STATUS for c in others),
            rejected_claims=sum(c["status"] == REJECTED_STATUS for c in others),
            fraud_review_claims=sum(c["status"] == FRAUD_REVIEW_STATUS for c in others),
            total_paid=sum(int(p["amount"]) for p in self._payments if p["policy_id"] in policy_ids),
            recent_claims=tuple(PastClaim(c["claim_id"], c["incident_date"], c["incident_type"], c["status"])
                                for c in others[:RECENT_CLAIMS_SHOWN]))
