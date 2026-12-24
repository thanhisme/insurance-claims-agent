"""The post-deploy smoke test, run over real HTTP against the app and against stand-in servers that misbehave."""
import asyncio
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import uvicorn

from claims_agent import smoke_test
from claims_agent.smoke_test import ENV_ACCESS_TOKEN, FAILED, PASSED, SKIPPED, run_smoke_test
from test_api import client  # noqa: F401  the in-memory app, needed by `signed`
from test_sign_in import signed, token  # noqa: F401  the app with sign-in turned on

NO_WAIT = {"health_attempts": 2, "health_pause_seconds": 0}


@contextmanager
def serve_app(app):
    """Serve a FastAPI app on a free local port for the length of a `with` block.

    Args:
        app: the ASGI app (FastAPI).
    Yields:
        str: the address, for example "http://127.0.0.1:50000".
    """
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[listener])), daemon=True)
    thread.start()
    while not server.started:
        thread.join(0.01)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)
        listener.close()


@contextmanager
def serve_answers(answers):
    """Serve fixed answers, as a stand-in for a broken deployment.

    Args:
        answers: the path and what to give; other paths get 404. A (status, body) tuple, or a function that takes the
            Authorization header ("" when absent) and returns such a tuple (dict[str, tuple[int, str] | Callable]).
    Yields:
        str: the address.
    """
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            answer = answers.get(self.path, (404, "{}"))
            status, body = answer(self.headers.get("Authorization", "")) if callable(answer) else answer
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *arguments):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def outcomes(results):
    """Reduce results to their outcomes.

    Args:
        results: what run_smoke_test returned (list[CheckResult]).
    Returns:
        list[str]: PASSED, FAILED or SKIPPED for each, in order.
    """
    return [result.outcome for result in results]


def test_a_healthy_app_with_sign_in_passes_every_check_including_the_signed_in_read(signed):  # noqa: F811
    with serve_app(signed.app) as address:
        results = run_smoke_test(address, token("A01"), **NO_WAIT)
    assert outcomes(results) == [PASSED] * 4, results


def test_without_a_token_the_signed_in_read_is_skipped_and_the_rest_pass(signed):  # noqa: F811
    with serve_app(signed.app) as address:
        results = run_smoke_test(address, **NO_WAIT)
    assert outcomes(results) == [PASSED, PASSED, PASSED, SKIPPED], results


def test_a_token_the_server_does_not_accept_fails_only_the_signed_in_read(signed):  # noqa: F811
    with serve_app(signed.app) as address:
        results = run_smoke_test(address, "not-a-token", **NO_WAIT)
    assert outcomes(results) == [PASSED, PASSED, PASSED, FAILED], results
    assert "401" in results[-1].detail


def test_an_open_server_fails_both_refusal_checks():
    with serve_answers({"/health": (200, '{"status": "ok"}'), "/me": (200, "{}")}) as address:
        results = run_smoke_test(address, **NO_WAIT)
    assert outcomes(results) == [PASSED, FAILED, FAILED, SKIPPED], results


def test_a_server_that_accepts_any_token_fails_the_made_up_token_check():
    trusts_everyone = lambda authorization: (200, "{}") if authorization else (401, "{}")  # noqa: E731
    with serve_answers({"/health": (200, '{"status": "ok"}'), "/me": trusts_everyone}) as address:
        results = run_smoke_test(address, **NO_WAIT)
    assert outcomes(results) == [PASSED, PASSED, FAILED, SKIPPED], results


@pytest.mark.parametrize("answer", [(503, '{"status": "ok"}'), (200, "<html>not json</html>"), (200, '{"status": "down"}'), (200, "[]")])
def test_a_server_that_is_not_healthy_fails_the_health_check_and_stops_there(answer):
    with serve_answers({"/health": answer}) as address:
        results = run_smoke_test(address, **NO_WAIT)
    assert outcomes(results) == [FAILED], results


def test_a_server_that_cannot_be_reached_fails_the_health_check_after_trying_again():
    free_port = socket.socket()
    free_port.bind(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{free_port.getsockname()[1]}"
    free_port.close()  # nobody listens there now
    results = run_smoke_test(address, **NO_WAIT)
    assert outcomes(results) == [FAILED] and "no answer" in results[0].detail


def test_the_health_check_waits_for_a_server_that_is_still_starting(monkeypatch):
    answers = iter([(503, "{}"), (200, '{"status": "ok"}')])
    monkeypatch.setattr(smoke_test, "fetch", lambda address, path, access_token="": next(answers))
    pauses = []
    monkeypatch.setattr(smoke_test.time, "sleep", pauses.append)
    result = smoke_test.check_health("http://unused", attempts=3, pause_seconds=7)
    assert result.outcome == PASSED and pauses == [7]


def test_the_command_prints_one_line_per_check_and_exits_normally_when_all_pass(signed, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv(ENV_ACCESS_TOKEN, token("A01"))
    with serve_app(signed.app) as address:
        smoke_test.main([address])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 4 and all(line.startswith("PASSED") for line in lines)


def test_the_command_exits_with_1_when_a_check_fails_and_never_prints_the_token(capsys, monkeypatch):
    monkeypatch.setenv(ENV_ACCESS_TOKEN, "secret-token-value")
    with serve_answers({"/health": (503, "{}")}) as address:
        monkeypatch.setattr(smoke_test, "HEALTH_ATTEMPTS", 1)
        monkeypatch.setattr(smoke_test, "run_smoke_test", lambda address, token: run_smoke_test(address, token, **NO_WAIT))
        with pytest.raises(SystemExit) as stopped:
            smoke_test.main([address])
    assert stopped.value.code == 1
    assert "secret-token-value" not in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [[], ["one", "two"]])
def test_the_command_explains_its_usage_when_the_address_is_missing(arguments):
    with pytest.raises(SystemExit) as stopped:
        smoke_test.main(arguments)
    assert "Usage" in str(stopped.value)
