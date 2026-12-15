"""Records the result of each check step in an experiment file and prints a pass/fail summary at the end."""
import sys
import time
import traceback
from contextlib import contextmanager

from env_vars import scrub


class Report:
    """List of the check-step results of one experiment file.

    Args:
        title: experiment name printed at the top (str).
    """

    def __init__(self, title):
        self.title = title
        self.rows = []  # (step name, passed?, detail, seconds)
        print(f"=== {title} ===")

    @contextmanager
    def step(self, name):
        """Run one step; an error is recorded instead of stopping the whole file.

        Args:
            name: step name (str).
        Yields:
            dict: the step fills in "detail" (str) and may set "ok" = False to report a failure without raising.
        """
        info = {"ok": True, "detail": ""}
        started = time.perf_counter()
        try:
            yield info
        except Exception as ex:  # one failed step must not block the later steps
            info["ok"] = False
            info["detail"] = scrub(f"{type(ex).__name__}: {ex}")[:300]
            if "-v" in sys.argv:
                print(scrub(traceback.format_exc()))
        seconds = time.perf_counter() - started
        self.rows.append((name, info["ok"], scrub(str(info["detail"])), seconds))
        print(f"[{'PASS' if info['ok'] else 'FAIL'}] {name} ({seconds:.1f}s) {scrub(str(info['detail']))}")

    def finish(self):
        """Print the summary line and exit with code 1 if any step failed.

        Returns:
            None. Calls sys.exit(1) if any step did not pass.
        """
        failed = [r for r in self.rows if not r[1]]
        print(f"--- {self.title}: {len(self.rows) - len(failed)}/{len(self.rows)} steps passed ---")
        if failed:
            sys.exit(1)
