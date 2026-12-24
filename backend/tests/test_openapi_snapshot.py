"""The OpenAPI description kept for the web app is the one the API gives now."""
from pathlib import Path

import pytest

from claims_agent.api.openapi_snapshot import main, openapi_text

SNAPSHOT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "openapi.json"
UPDATE_COMMAND = "cd backend && uv run python -m claims_agent.api.openapi_snapshot ../frontend/lib/openapi.json && cd ../frontend && npm run schema"


def test_the_snapshot_for_the_web_app_is_current():
    assert SNAPSHOT.read_text(encoding="utf-8") == openapi_text(), f"The API changed. Update the web app's copy and types: {UPDATE_COMMAND}"


def test_the_description_is_stable_text_that_ends_with_a_newline():
    text = openapi_text()
    assert text == openapi_text() and text.endswith("}\n") and '"/claims"' in text


def test_the_command_writes_the_description_to_the_named_file(tmp_path):
    target = tmp_path / "openapi.json"
    main([str(target)])
    assert target.read_text(encoding="utf-8") == openapi_text()


@pytest.mark.parametrize("arguments", [[], ["a.json", "b.json"]])
def test_the_command_needs_exactly_one_path(arguments):
    with pytest.raises(SystemExit, match="Usage"):
        main(arguments)
