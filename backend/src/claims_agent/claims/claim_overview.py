"""What the dashboard reads about claims and past decisions."""
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ClaimOverview:
    """The bookkeeping facts of one claim.

    Args:
        claim_id: for example "CL-1002" (str).
        status: the status in the claim table, for example "submitted" (str).
        fraud_flag: flagged in the table or by the system (bool).
        assigned_to: adjuster id, None when unassigned (str or None).
        reported_date: the day the customer reported it (date).
        table_paid_amount: VND paid before this system ran, None when the sample tables hold no payment (int or None).
    """

    claim_id: str
    status: str
    fraud_flag: bool
    assigned_to: str
    reported_date: date
    table_paid_amount: int = None


@dataclass(frozen=True)
class PastDecision:
    """A decision recorded in the sample tables, from before this system ran.

    Args:
        claim_id: the claim (str).
        decided_by: account id, "SYSTEM" for an automatic approval (str).
        decision: "approve", "modify" or "reject" (str).
        decided_on: the day of the decision (date).
    """

    claim_id: str
    decided_by: str
    decision: str
    decided_on: date
