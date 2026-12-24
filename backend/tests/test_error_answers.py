"""An error nobody handled becomes a 500 with a message, with the headers a page on another address needs to read it."""
import asyncio

import pytest

from claims_agent.api.error_answers import ErrorAnswerMiddleware
from test_api import CLAIM, MANAGER, as_account
from test_api import client  # noqa: F401  the in-memory app
from test_model_outage import fail_model_at

PAGE_ORIGIN = "http://localhost:3000"  # the default of CLAIMS_CORS_ORIGINS


def test_a_failure_answers_500_with_a_message_that_names_only_the_kind_of_error(client):  # noqa: F811
    fail_model_at(client, 0)
    answer = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account(MANAGER))
    assert answer.status_code == 500 and answer.headers["content-type"].startswith("application/json")
    assert answer.json() == {"message": "The request failed (ModelOutage). Try again in a moment."}


def test_the_message_reaches_a_page_on_another_address(client):  # noqa: F811
    fail_model_at(client, 0)
    answer = client.post(f"/claims/{CLAIM}/run-agent", headers={**as_account(MANAGER), "Origin": PAGE_ORIGIN})
    assert answer.status_code == 500 and answer.headers["access-control-allow-origin"] == PAGE_ORIGIN


def test_a_refusal_keeps_its_own_status_and_text(client):  # noqa: F811
    answer = client.post(f"/claims/{CLAIM}/run-agent", headers=as_account("A99"))
    assert answer.status_code == 401 and "message" not in answer.json()


def test_an_answer_that_already_started_cannot_be_replaced_so_the_error_is_passed_on():
    sent = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("the stream broke")

    async def send(message):
        sent.append(message["type"])

    with pytest.raises(RuntimeError):
        asyncio.run(ErrorAnswerMiddleware(app)({"type": "http"}, None, send))
    assert sent == ["http.response.start"]
