"""Runs a piece of work in a thread and turns the events it reports into a server-sent event stream."""
import json
import logging
import queue
import threading

from claims_agent.streaming.run_events import RunEvent, RunEventType

KEEP_ALIVE_SECONDS = 15.0  # proxies close a silent connection, and one model call can take longer than that
KEEP_ALIVE_FRAME = ": keep-alive\n\n"  # a comment line, which readers of the stream ignore
logger = logging.getLogger(__name__)


def event_frame(event):
    """Write one event in the server-sent event format.

    Args:
        event: the event (RunEvent).
    Returns:
        str: an "event:" line, a "data:" line with JSON, and a blank line.
    """
    return f"event: {event.type}\ndata: {json.dumps(event.data, default=str)}\n\n"


def stream_events(work, keep_alive_seconds=KEEP_ALIVE_SECONDS):
    """Run `work` in its own thread and yield its events as they arrive.

    The work runs to its end even when the reader goes away, so a closed browser tab never leaves a claim half handled.

    Args:
        work: does the run (callable taking `emit`, itself a callable taking a RunEvent).
        keep_alive_seconds: silence after which a comment is sent to hold the connection (float, above 0).
    Yields:
        str: frames of the stream. A failure of `work` ends it with an ERROR event that names only the kind of error.
    """
    events = queue.Queue()
    finished = object()

    def run():
        """Do the work and always close the stream, whatever happens."""
        try:
            work(events.put)
        except Exception as error:  # the reader must hear about any failure, the details stay in the server log
            logger.exception("An agent run failed while it was streamed")
            events.put(RunEvent(RunEventType.ERROR, {"message": f"The agent run failed ({type(error).__name__})."}))
        finally:
            events.put(finished)

    threading.Thread(target=run, daemon=True).start()
    while True:
        try:
            event = events.get(timeout=keep_alive_seconds)
        except queue.Empty:
            yield KEEP_ALIVE_FRAME
            continue
        if event is finished:
            return
        yield event_frame(event)
