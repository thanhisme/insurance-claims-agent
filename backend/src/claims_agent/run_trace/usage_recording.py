"""Records what a run used when it ends, whether it finished or failed."""
import logging
from contextlib import contextmanager

from claims_agent.run_trace.recorder import RunRecorder
from claims_agent.run_trace.usage import RunUsage
from claims_agent.tools.clock import now_iso

logger = logging.getLogger(__name__)


@contextmanager
def recording_usage(usage_log, kind, actor, claim_id=None, clock=now_iso):
    """Watch one run and add its usage to the log when the block ends.

    A failed run is recorded too, because the calls it made were already spent. A run that called no model and
    was not blocked leaves no record.

    Args:
        usage_log: where the record goes (UsageLog).
        kind: what is running (RunKind).
        actor: account id of who started it (str).
        claim_id: the claim it is about, None when there is none (str or None).
        clock: returns the current time as an ISO string (callable); replaced in tests.
    Yields:
        RunRecorder: pass it to the run as one of its callbacks.
    """
    recorder = RunRecorder()
    try:
        yield recorder
    finally:
        trace = recorder.trace()
        if trace.model_calls or trace.blocked_calls:
            record_usage(usage_log, RunUsage(clock(), kind, claim_id, actor, trace.model_calls, trace.input_tokens,
                                             trace.output_tokens, trace.cost_usd, trace.blocked_calls))


def record_usage(usage_log, usage):
    """Add a record, and only warn when that fails: the action it counts has already happened.

    Args:
        usage_log: where the record goes (UsageLog).
        usage: the record (RunUsage).
    """
    try:
        usage_log.record(usage)
    except Exception as error:
        logger.warning("usage was not recorded: %s", type(error).__name__)
