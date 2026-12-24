"""Measure how long a running API takes to answer, as p50 and p95, and how long the first stream event takes to arrive.

Run `python3 backend/src/claims_agent/latency_probe.py <address of the API>` from the repository root. It uses only the standard
library. The checks that read only (`/health`, and with a sign-in `/claims` and `/dashboard`) call no model and cost nothing.
The first request of a route is reported on its own: on a server that was idle it includes the wait for a cold start, and the
runs after it are the warm figures.

Sign-in, read from the environment so it never appears on a command line:
  LATENCY_PROBE_ACCESS_TOKEN  a staff access token (the deployed API);
  LATENCY_PROBE_ACCOUNT_ID    an account id such as A01 (an API started with CLAIMS_SIGN_IN=header).
Options:
  --runs N          requests per route after the first (default 30);
  --stream CLAIM    also start the agent on this claim and time the first event of the stream. THIS CALLS THE MODEL and, on a
                    deployed API, costs what a run costs; do it only on purpose. It also changes the claim.
Exit code 0 when every call answered 200, 1 otherwise.
"""
import math
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

ENV_ACCESS_TOKEN = "LATENCY_PROBE_ACCESS_TOKEN"
ENV_ACCOUNT_ID = "LATENCY_PROBE_ACCOUNT_ID"
ACCOUNT_HEADER = "X-Account-Id"
READ_ROUTES_WITHOUT_SIGN_IN = ("/health",)
READ_ROUTES_WITH_SIGN_IN = ("/claims", "/dashboard")
STREAM_PATH = "/claims/{claim_id}/run-agent/stream"
DEFAULT_RUNS = 30
REQUEST_SECONDS = 120
FIRST_STEP_LIMIT_SECONDS = 2.0  # the requirement: the first step of the stream appears within 2 seconds
EVENT_PREFIX = "event: "
DONE_EVENT = "done"
MILLISECONDS = 1000


@dataclass(frozen=True)
class Timing:
    """The times of one route.

    Attributes:
        name: what was measured, for example "GET /health" (str).
        first_seconds: the first request, which meets a cold server when it was idle (float).
        warm_seconds: the requests after it, in the order they ran (list[float]).
        failed: how many requests did not answer 200 (int).
    """

    name: str
    first_seconds: float
    warm_seconds: list
    failed: int


def percentile(values, share):
    """Read a percentile from a list of times, by the nearest-rank rule.

    Args:
        values: the measured times (list[float], not empty).
        share: which percentile, between 0 and 100 (float), for example 50 or 95.
    Returns:
        float: the value at that rank.
    Raises:
        ValueError: when `values` is empty or `share` is outside 0 to 100.
    """
    if not values:
        raise ValueError("there is nothing to measure")
    if not 0 <= share <= 100:
        raise ValueError("share must be between 0 and 100")
    ordered = sorted(values)
    rank = max(1, math.ceil(share / 100 * len(ordered)))
    return ordered[rank - 1]


def sign_in_headers(access_token="", account_id=""):
    """Make the headers that sign a request in.

    Args:
        access_token: a Bearer access token (str); wins when both are given.
        account_id: an account id for a server in header mode (str).
    Returns:
        dict[str, str]: the headers, empty when neither is given.
    """
    if access_token:
        return {"Authorization": f"Bearer {access_token}"}
    return {ACCOUNT_HEADER: account_id} if account_id else {}


def timed_get(address, path, headers):
    """Call a route with GET and time it until the whole answer has been read.

    Args:
        address: where the API listens (str).
        path: the route (str).
        headers: sign-in headers (dict).
    Returns:
        tuple[float, int]: the seconds it took and the HTTP status. A network failure counts as status 0.
    """
    request = urllib.request.Request(address.rstrip("/") + path, headers=headers)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_SECONDS) as response:
            response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    except OSError:
        status = 0
    return time.perf_counter() - started, status


def measure_route(address, path, headers, runs=DEFAULT_RUNS):
    """Time one route: the first request on its own, then `runs` more.

    Args:
        address: where the API listens (str).
        path: the route (str).
        headers: sign-in headers (dict).
        runs: how many warm requests (int, at least 1).
    Returns:
        Timing: the first time, the warm times and the number of requests that did not answer 200.
    """
    first_seconds, first_status = timed_get(address, path, headers)
    warm, failed = [], int(first_status != 200)
    for _ in range(runs):
        seconds, status = timed_get(address, path, headers)
        warm.append(seconds)
        failed += int(status != 200)
    return Timing(f"GET {path}", first_seconds, warm, failed)


def time_stream(address, claim_id, headers):
    """Start the agent on a claim and time the first event and the last one of the stream. This calls the model.

    Args:
        address: where the API listens (str).
        claim_id: the claim to run, for example "CL-1002" (str).
        headers: sign-in headers (dict).
    Returns:
        tuple[float, float, str]: seconds until the first event, seconds until the stream ended, and the name of the last
        event ("done" for a run that finished). Both times are 0.0 when the call was refused or never answered.
    """
    request = urllib.request.Request(address.rstrip("/") + STREAM_PATH.format(claim_id=claim_id), data=b"", headers=headers,
                                     method="POST")
    started = time.perf_counter()
    first_event_seconds, last_event = 0.0, ""
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_SECONDS) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8").rstrip("\n")
                if not line.startswith(EVENT_PREFIX):  # keep-alive comments and data lines are not events
                    continue
                first_event_seconds = first_event_seconds or time.perf_counter() - started
                last_event = line.removeprefix(EVENT_PREFIX)
    except OSError:
        return 0.0, 0.0, ""
    return first_event_seconds, time.perf_counter() - started, last_event


def format_milliseconds(seconds):
    """Write a time in milliseconds without decimals.

    Args:
        seconds: the time (float).
    Returns:
        str: for example "1234 ms".
    """
    return f"{round(seconds * MILLISECONDS)} ms"


def describe(timing):
    """Write one line for a route.

    Args:
        timing: the measured times (Timing).
    Returns:
        str: the first request, then the warm count, p50, p95 and the slowest.
    """
    warm = timing.warm_seconds
    return (f"{timing.name:<14} first {format_milliseconds(timing.first_seconds):>9} | warm n={len(warm)} "
            f"p50 {format_milliseconds(percentile(warm, 50)):>8} p95 {format_milliseconds(percentile(warm, 95)):>8} "
            f"max {format_milliseconds(max(warm)):>8} | not 200: {timing.failed}")


def parse_options(arguments):
    """Read the command line.

    Args:
        arguments: the command line without the program name (list[str]).
    Returns:
        tuple[str, int, str]: the address, the number of warm requests and the claim to stream ("" for none).
    Raises:
        SystemExit: with a usage message when the line is not understood.
    """
    usage = "Usage: python3 latency_probe.py <address of the API> [--runs N] [--stream CLAIM]"
    address, runs, claim_id, rest = "", DEFAULT_RUNS, "", list(arguments)
    try:
        while rest:
            item = rest.pop(0)
            if item == "--runs":
                runs = int(rest.pop(0))
            elif item == "--stream":
                claim_id = rest.pop(0)
            elif item.startswith("--") or address:
                raise ValueError(item)
            else:
                address = item
    except (ValueError, IndexError):
        raise SystemExit(usage) from None
    if not address or runs < 1:
        raise SystemExit(usage)
    return address, runs, claim_id


def main(arguments):
    """Measure the routes named by the sign-in found in the environment and print one line each.

    Args:
        arguments: the command line without the program name (list[str]), see parse_options.
    Raises:
        SystemExit: with code 1 when a request did not answer 200 or the stream did not finish, or a usage message.
    """
    address, runs, claim_id = parse_options(arguments)
    headers = sign_in_headers(os.environ.get(ENV_ACCESS_TOKEN, ""), os.environ.get(ENV_ACCOUNT_ID, ""))
    paths = READ_ROUTES_WITHOUT_SIGN_IN + (READ_ROUTES_WITH_SIGN_IN if headers else ())
    timings = [measure_route(address, path, headers, runs) for path in paths]
    for timing in timings:
        print(describe(timing))
    if not headers:
        print(f"Set {ENV_ACCESS_TOKEN} or {ENV_ACCOUNT_ID} to measure the routes that need a sign-in.")
    problems = sum(timing.failed for timing in timings)
    if claim_id:
        first, total, last_event = time_stream(address, claim_id, headers)
        verdict = "within" if 0 < first <= FIRST_STEP_LIMIT_SECONDS else "OVER"
        print(f"stream {claim_id}: first event {format_milliseconds(first)} ({verdict} {FIRST_STEP_LIMIT_SECONDS:g} s), "
              f"ended after {format_milliseconds(total)} with '{last_event}'")
        problems += int(last_event != DONE_EVENT)
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
