"""The read tools answer an unknown claim id with a message, never a crash, so the model can correct itself."""
from pathlib import Path

import pytest

from claims_agent.claims.csv_repository import CsvClaimRepository
from claims_agent.claims.validity import load_validity_checker
from claims_agent.tool_names import ToolName
from claims_agent.tools.read_tools import CLAIM_NOT_FOUND_MESSAGE, build_read_tools

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "csv"


@pytest.mark.parametrize("tool_name", [ToolName.GET_CLAIM_DETAILS, ToolName.CALCULATE_PAYOUT, ToolName.CHECK_CLAIM_VALIDITY,
                                       ToolName.CHECK_FRAUD_SIGNALS])
def test_an_unknown_claim_id_gives_the_not_found_message(tool_name):
    tools = {tool.name: tool for tool in build_read_tools(CsvClaimRepository(DATA_DIR), validity_checker=load_validity_checker())}
    assert tools[tool_name].invoke({"claim_id": "CL-9999"}) == CLAIM_NOT_FOUND_MESSAGE


def test_the_validity_tool_is_offered_only_with_a_checker():
    names = {tool.name for tool in build_read_tools(CsvClaimRepository(DATA_DIR))}
    assert ToolName.CHECK_CLAIM_VALIDITY not in names and ToolName.GET_CLAIM_DETAILS in names
