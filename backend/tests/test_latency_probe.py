"""The latency probe, and the promise behind the 2 second requirement: the first event of a run does not wait for the model."""
import threading
import urllib.request

import pytest

from claims_agent import latency_probe
from claims_agent.latency_probe import (ACCOUNT_HEADER, ENV_ACCOUNT_ID, ENV_ACCESS_TOKEN, FIRST_STEP_LIMIT_SECONDS, Timing, measure_route,
                                       percentile, sign_in_headers, time_stream)
from claims_agent.llm.scripted_model import ScriptedChatModel
from test_api import CLAIM, JUNIOR_OWNER, agent_replies, as_account
from test_api import client  # noqa: F401  the in-memory app
from test_smoke_test import serve_answers, serve_app

MODEL_WAIT_SECONDS = 10  # a model that is never released must not hang the test run
SIGNED_IN = {ACCOUNT_HEADER: JUNIOR_OWNER}


class HeldModel(ScriptedChatModel):
    """A scripted model that does not answer until the test lets it, as a slow provider."""

    release: threading.Event
    started: threading.Event

    def _generate(self, messages, stop=None, run_manager=None, **keywords):
        """Say a call has started, wait for the release, then reply as scripted.

        Args:
            messages: the conversation sent to the model (list[BaseMessage]).
        Returns:
            ChatResult: the next prepared reply.
        """
        self.started.set()
        self.release.wait(MODEL_WAIT_SECONDS)
        return super()._generate(messages, stop, run_manager, **keywords)


@pytest.mark.parametrize("share,expected", [(0, 1), (50, 3), (95, 5), (100, 5)])
def test_a_percentile_is_the_value_at_its_rank(share, expected):
    assert percentile([5, 1, 4, 2, 3], share) == expected


def test_a_percentile_of_one_value_is_that_value_and_bad_input_is_refused():
    assert percentile([0.25], 95) == 0.25
    for values, share in (([], 50), ([1.0], -1), ([1.0], 101)):
        with pytest.raises(ValueError):
            percentile(values, share)


def test_a_token_wins_over_an_account_and_nothing_gives_no_headers():
    assert sign_in_headers("abc", "A01") == {"Authorization": "Bearer abc"}
    assert sign_in_headers("", "A01") == {ACCOUNT_HEADER: "A01"} and sign_in_headers() == {}


def test_a_route_is_timed_once_for_the_first_request_and_again_for_each_warm_run():
    with serve_answers({"/health": (200, "{}")}) as address:
        timing = measure_route(address, "/health", {}, runs=5)
    assert timing.name == "GET /health" and len(timing.warm_seconds) == 5 and timing.failed == 0
    assert timing.first_seconds > 0 and all(seconds > 0 for seconds in timing.warm_seconds)


def test_answers_that_are_not_200_and_a_server_that_is_gone_are_counted_as_failed():
    with serve_answers({"/claims": (500, "{}")}) as address:
        assert measure_route(address, "/claims", {}, runs=3).failed == 4
    assert measure_route(address, "/claims", {}, runs=2).failed == 3  # the stand-in server has stopped


def test_the_first_event_of_a_streamed_run_comes_before_the_end_and_the_run_finishes(client):  # noqa: F811
    with serve_app(client.app) as address:
        first, total, last_event = time_stream(address, CLAIM, SIGNED_IN)
    assert 0 < first <= total and last_event == "done" and first < FIRST_STEP_LIMIT_SECONDS


def test_a_refused_stream_reports_no_event(client):  # noqa: F811
    with serve_app(client.app) as address:
        assert time_stream(address, CLAIM, {ACCOUNT_HEADER: "A99"}) == (0.0, 0.0, "")


def test_the_first_event_arrives_while_the_model_has_not_answered_yet(client):  # noqa: F811
    release, started = threading.Event(), threading.Event()
    client.app.state.claims.model_factory = lambda: HeldModel(replies=agent_replies(), release=release, started=started)
    with serve_app(client.app) as address:
        request = urllib.request.Request(f"{address}/claims/{CLAIM}/run-agent/stream", data=b"", headers=as_account(JUNIOR_OWNER),
                                         method="POST")
        with urllib.request.urlopen(request, timeout=MODEL_WAIT_SECONDS) as response:
            first_line = response.readline().decode()
            assert first_line == "event: thinking\n"
            assert started.wait(MODEL_WAIT_SECONDS) and not release.is_set()  # the model is still thinking
            release.set()
            assert "event: done" in response.read().decode()


def test_the_command_prints_a_line_per_route_and_asks_for_a_sign_in_when_it_has_none(client, capsys, monkeypatch):  # noqa: F811
    monkeypatch.delenv(ENV_ACCESS_TOKEN, raising=False)
    monkeypatch.delenv(ENV_ACCOUNT_ID, raising=False)
    with serve_app(client.app) as address:
        latency_probe.main([address, "--runs", "3"])
        lines = capsys.readouterr().out.splitlines()
        assert lines[0].startswith("GET /health") and "p95" in lines[0] and ENV_ACCOUNT_ID in lines[-1]
        monkeypatch.setenv(ENV_ACCOUNT_ID, JUNIOR_OWNER)
        latency_probe.main([address, "--runs", "3", "--stream", CLAIM])
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[1] for line in lines[:3]] == ["/health", "/claims", "/dashboard"]
    assert lines[3].startswith(f"stream {CLAIM}: first event") and "within 2 s" in lines[3] and lines[3].endswith("with 'done'")


def test_the_command_exits_with_1_when_a_route_does_not_answer_200(monkeypatch, capsys):
    monkeypatch.delenv(ENV_ACCESS_TOKEN, raising=False)
    with serve_answers({"/health": (503, "{}")}) as address:
        with pytest.raises(SystemExit) as stopped:
            latency_probe.main([address, "--runs", "2"])
    assert stopped.value.code == 1 and "not 200: 3" in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [[], ["a", "b"], ["a", "--runs"], ["a", "--runs", "x"], ["a", "--runs", "0"], ["a", "--stream"], ["a", "--oops"]])
def test_a_command_line_that_is_not_understood_prints_the_usage(arguments):
    with pytest.raises(SystemExit) as stopped:
        latency_probe.parse_options(arguments)
    assert "Usage" in str(stopped.value)


def test_a_timing_line_has_the_first_request_the_percentiles_and_the_failures():
    line = latency_probe.describe(Timing("GET /x", 1.5, [0.1, 0.2, 0.3, 0.4], 2))
    assert "first   1500 ms" in line and "p50   200 ms" in line and "p95   400 ms" in line and line.endswith("not 200: 2")
