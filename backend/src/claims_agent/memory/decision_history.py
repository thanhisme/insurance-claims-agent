"""Past decisions in which a person changed the agent's proposed amount, read from the sample tables."""
import csv
from dataclasses import dataclass
from pathlib import Path

MODIFY_DECISION = "modify"  # value of claim_decisions.decision when a person changed the amount


@dataclass(frozen=True)
class PastModification:
    """One past claim where a person lowered the proposed payout.

    Args:
        claim_id: the claim (str).
        garage: the repair garage (str).
        labour_amount: labour cost of the claim in VND (int > 0).
        proposed_payout: what the agent proposed, in VND (int).
        final_payout: what the person set, in VND (int).
    """

    claim_id: str
    garage: str
    labour_amount: int
    proposed_payout: int
    final_payout: int


def load_past_modifications(data_dir):
    """Read the decisions where a person lowered the proposal.

    Args:
        data_dir: folder holding claims.csv and claim_decisions.csv (Path or str).
    Returns:
        list[PastModification]: one per modified decision whose claim has a garage and labour cost, in table order.
    Raises:
        FileNotFoundError: if a table is missing.
    """
    with open(Path(data_dir) / "claims.csv", newline="", encoding="utf-8") as f:
        claims = {row["claim_id"]: row for row in csv.DictReader(f)}
    modifications = []
    with open(Path(data_dir) / "claim_decisions.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            claim = claims.get(row["claim_id"])
            proposed, final = int(row["agent_proposed_payout"]), int(row["final_payout"])
            if row["decision"] == MODIFY_DECISION and claim and claim["repair_garage"] and int(claim["repair_labor_amount"]) > 0 \
                    and final < proposed:
                modifications.append(PastModification(row["claim_id"], claim["repair_garage"], int(claim["repair_labor_amount"]),
                                                      proposed, final))
    return modifications
