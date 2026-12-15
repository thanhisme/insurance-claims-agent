"""Loads the Vietnamese sample texts used as experiment inputs, so no script has Vietnamese strings inline."""
import json
from pathlib import Path

SAMPLES_PATH = Path(__file__).resolve().parents[3] / "data" / "vietnamese_samples.json"


def load_samples():
    """Read data/vietnamese_samples.json.

    Returns:
        dict: sample name -> text (str), or a list of chat messages for the memory conversation.
    Raises:
        FileNotFoundError: if the file is missing.
    """
    with open(SAMPLES_PATH, encoding="utf-8") as f:
        return json.load(f)
