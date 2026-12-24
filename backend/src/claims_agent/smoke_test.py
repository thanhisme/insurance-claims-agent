"""Quick check of a running API after a deploy: it is up, it refuses strangers, and (with a token) it reads the database.

Run `python3 backend/src/claims_agent/smoke_test.py <address of the API>` from the repository root. It uses only the
standard library, so a CI runner needs no install. To also check a signed-in read, put a staff access token in the
environment variable SMOKE_TEST_ACCESS_TOKEN first (never on the command line).
Exit code 0 when every check passed or was skipped, 1 when one failed.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

ENV_ACCESS_TOKEN = "SMOKE_TEST_ACCESS_TOKEN"
HEALTH_PATH = "/health"
SIGNED_IN_PATH = "/me"  # needs a sign-in but touches no claim
DATABASE_READ_PATH = "/dashboard"  # reads the claims, so it fails when the database cannot be reached
UNTRUSTED_TOKEN = "not-a-token"
PASSED, FAILED, SKIPPED = "passed", "failed", "skipped"
REQUEST_SECONDS = 60  # the first request after a quiet period waits for a cold start
HEALTH_ATTEMPTS = 5
HEALTH_PAUSE_SECONDS = 10


@dataclass(frozen=True)
class CheckResult:
    """The outcome of one check.

    Attributes:
        name: what was checked (str).
        outcome: PASSED, FAILED or SKIPPED (str).
        detail: one line on what was seen (str).
    """

    name: str
    outcome: str
    detail: str


def fetch(address, path, access_token=""):
    """Call the API once with GET.

    Args:
        address: where the API listens, for example "https://host/" (str); a trailing slash is allowed.
        path: the route, starting with a slash (str).
        access_token: sent as a Bearer token when not empty (str).
    Returns:
        tuple[int, str]: the HTTP status and the body. A 4xx or 5xx answer is a result, not an error.
    Raises:
        OSError: when the server cannot be reached or does not answer in time.
    """
    request = urllib.request.Request(address.rstrip("/") + path)
    if access_token:
        request.add_header("Authorization", f"Bearer {access_token}")
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_SECONDS) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", errors="replace")


def _check_status(name, address, path, expected_status, access_token=""):
    """Run one call and compare its status with the expected one.

    Args:
        name: the label of the check (str).
        address: where the API listens (str).
        path: the route (str).
        expected_status: the HTTP status that counts as a pass (int).
        access_token: sent as a Bearer token when not empty (str).
    Returns:
        CheckResult: PASSED when the status matched, FAILED when not or when the server could not be reached.
    """
    try:
        status, _ = fetch(address, path, access_token)
    except OSError as error:
        return CheckResult(name, FAILED, f"no answer: {error}")
    outcome = PASSED if status == expected_status else FAILED
    return CheckResult(name, outcome, f"GET {path} answered {status}, expected {expected_status}")


def check_health(address, attempts=HEALTH_ATTEMPTS, pause_seconds=HEALTH_PAUSE_SECONDS):
    """Check that the server is up, trying again while it starts.

    Args:
        address: where the API listens (str).
        attempts: how many times to try before giving up (int, at least 1).
        pause_seconds: wait between two tries (float, 0 or more).
    Returns:
        CheckResult: PASSED when /health answers 200 with {"status": "ok"}; FAILED with the last thing seen otherwise.
    """
    name = "the server is up"
    detail = "not tried"
    for attempt in range(attempts):
        if attempt:
            time.sleep(pause_seconds)
        try:
            status, body = fetch(address, HEALTH_PATH)
        except OSError as error:
            detail = f"no answer: {error}"
            continue
        if status == 200 and _says_ok(body):
            return CheckResult(name, PASSED, f"GET {HEALTH_PATH} answered 200 ok")
        detail = f"GET {HEALTH_PATH} answered {status}"
    return CheckResult(name, FAILED, detail)


def _says_ok(body):
    """Tell whether a health answer reports a working server.

    Args:
        body: the response text (str).
    Returns:
        bool: True when it is JSON with status "ok".
    """
    try:
        return json.loads(body).get("status") == "ok"
    except (ValueError, AttributeError):
        return False


def check_refuses_without_sign_in(address):
    """Check that a call with no token is refused, so the deployed API is not open.

    Args:
        address: where the API listens (str).
    Returns:
        CheckResult: PASSED when the answer is 401.
    """
    return _check_status("a call without a token is refused", address, SIGNED_IN_PATH, 401)


def check_refuses_untrusted_token(address):
    """Check that a made-up token is refused, so the server really verifies tokens.

    Args:
        address: where the API listens (str).
    Returns:
        CheckResult: PASSED when the answer is 401.
    """
    return _check_status("a made-up token is refused", address, SIGNED_IN_PATH, 401, UNTRUSTED_TOKEN)


def check_signed_in_read(address, access_token):
    """Check that a real sign-in can read the claims, which proves the database is reachable.

    Args:
        address: where the API listens (str).
        access_token: a staff access token (str); when empty the check is skipped.
    Returns:
        CheckResult: SKIPPED without a token, PASSED when the dashboard answers 200.
    """
    name = "a signed-in read works"
    if not access_token:
        return CheckResult(name, SKIPPED, f"set {ENV_ACCESS_TOKEN} to run it")
    return _check_status(name, address, DATABASE_READ_PATH, 200, access_token)


def run_smoke_test(address, access_token="", health_attempts=HEALTH_ATTEMPTS, health_pause_seconds=HEALTH_PAUSE_SECONDS):
    """Run every check against one deployed API.

    Args:
        address: where the API listens (str).
        access_token: a staff access token for the signed-in read (str); empty skips that check.
        health_attempts: tries for the health check (int, at least 1).
        health_pause_seconds: wait between tries (float, 0 or more).
    Returns:
        list[CheckResult]: one result per check, in order. When the server is not up, the other checks are not run.
    """
    health = check_health(address, health_attempts, health_pause_seconds)
    if health.outcome == FAILED:
        return [health]
    return [health, check_refuses_without_sign_in(address), check_refuses_untrusted_token(address),
            check_signed_in_read(address, access_token)]


def main(arguments):
    """Run the checks named on the command line and print one line per check.

    Args:
        arguments: the command line without the program name (list[str]); one item, the address of the API.
    Raises:
        SystemExit: with a usage message when the address is missing; with code 1 when a check failed.
    """
    if len(arguments) != 1:
        raise SystemExit("Usage: python3 smoke_test.py <address of the API>  (SMOKE_TEST_ACCESS_TOKEN is optional)")
    results = run_smoke_test(arguments[0], os.environ.get(ENV_ACCESS_TOKEN, ""))
    for result in results:
        print(f"{result.outcome.upper():8} {result.name}: {result.detail}")
    if any(result.outcome == FAILED for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
