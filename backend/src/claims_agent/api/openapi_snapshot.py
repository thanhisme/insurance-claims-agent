"""Write the API's OpenAPI description to a file, so the web app's types can be checked against it.

Run `uv run python -m claims_agent.api.openapi_snapshot ../frontend/lib/openapi.json` from `backend/` after changing a route or a schema.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from claims_agent.api.app import create_app

INDENT = 2


def openapi_text():
    """Describe the API the way the running app would, as stable text.

    Returns:
        str: the OpenAPI document as JSON with sorted keys and a final newline, so it only changes when the API does.
    """
    app = create_app(SimpleNamespace(database=None))  # describing the routes needs no stores
    return json.dumps(app.openapi(), indent=INDENT, sort_keys=True) + "\n"


def main(arguments):
    """Write the description to the file named on the command line.

    Args:
        arguments: the command line without the program name (list[str]); one item, the path to write.
    Raises:
        SystemExit: when the path is missing.
    """
    if len(arguments) != 1:
        raise SystemExit("Usage: python -m claims_agent.api.openapi_snapshot <path of the json file>")
    Path(arguments[0]).write_text(openapi_text(), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
