"""The results file of an eval run: one JSON line per claim, so a stopped run can continue."""
import json
from pathlib import Path

from claims_agent.evaluation.observed_outcome import ObservedOutcome


def load_outcomes(path):
    """Read the outcomes saved so far.

    Args:
        path: the JSONL results file (Path or str); it need not exist.
    Returns:
        dict[str, ObservedOutcome]: by claim id; when a claim appears twice the later line wins.
    """
    path = Path(path)
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        outcomes = [ObservedOutcome.from_json(json.loads(line)) for line in f if line.strip()]
    return {outcome.claim_id: outcome for outcome in outcomes}


def append_outcome(path, outcome):
    """Add one outcome to the file, creating the folder and file when needed.

    Args:
        path: the JSONL results file (Path or str).
        outcome: the outcome to save (ObservedOutcome).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(outcome.to_json()) + "\n")
