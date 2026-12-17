"""The claims of one customer, as the sample tables hold them."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CustomerClaim:
    """One claim of a customer, with only what the customer may be told from the tables.

    Args:
        claim_id: for example "CL-1002" (str).
        incident_date: ISO date of the incident (str).
        reported_date: ISO date the customer reported it (str).
        incident_type: collision, fire, flood or theft (str).
        table_paid_amount: VND paid before this system ran, None when the tables hold no payment (int or None).
    """

    claim_id: str
    incident_date: str
    reported_date: str
    incident_type: str
    table_paid_amount: int = None


@dataclass(frozen=True)
class CustomerClaims:
    """A customer and all their claims, over all their policies.

    Args:
        full_name: the customer's name (str).
        claims: newest incident first (tuple[CustomerClaim]).
    """

    full_name: str
    claims: tuple
