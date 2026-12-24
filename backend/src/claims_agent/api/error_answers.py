"""Turns an unexpected failure into a JSON answer with a message, so the page can show it instead of an empty error."""
import logging

from fastapi import status
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
FAILED_MESSAGE = "The request failed ({kind}). Try again in a moment."


class ErrorAnswerMiddleware:
    """Answer 500 with `{"message": ...}` when a request ends in an error nobody handled.

    The message names only the kind of error; the details go to the server log. It sits inside the CORS middleware, so
    the answer carries the headers that let a page on another address read it. An answer that has already started
    (a stream) cannot be replaced, so the error is passed on.

    Args:
        app: the ASGI app to wrap.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        """Run the request; answer 500 with a message when it raises before anything was sent.

        Args:
            scope: the ASGI scope (dict).
            receive: the ASGI receive callable.
            send: the ASGI send callable.
        Raises:
            Exception: the original error, when the answer had already started.
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_and_note(message):
            """Pass a message on, and note that the answer has started."""
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        except Exception as error:
            logger.exception("A request failed")
            if started:
                raise
            answer = JSONResponse({"message": FAILED_MESSAGE.format(kind=type(error).__name__)},
                                  status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
            await answer(scope, receive, send)
