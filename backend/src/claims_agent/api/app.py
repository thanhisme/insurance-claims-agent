"""Builds the FastAPI application."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from claims_agent.api import routes_accounts, routes_claims, routes_copilot, routes_customer, routes_dashboard, routes_proposals, routes_stream, routes_system
from claims_agent.api.error_answers import ErrorAnswerMiddleware
from claims_agent.claims.review_errors import ReviewError, ReviewErrorCode

ENV_CORS_ORIGINS = "CLAIMS_CORS_ORIGINS"  # comma-separated origins allowed to call the API from a browser
DEFAULT_CORS_ORIGINS = "http://localhost:3000"

REVIEW_ERROR_STATUS = {
    ReviewErrorCode.NO_PENDING_PROPOSAL: status.HTTP_409_CONFLICT,
    ReviewErrorCode.NOT_UNDER_FRAUD_CHECK: status.HTTP_409_CONFLICT,
    ReviewErrorCode.NOTHING_TO_PAY: status.HTTP_409_CONFLICT,
    ReviewErrorCode.NOT_PERMITTED: status.HTTP_403_FORBIDDEN,
    ReviewErrorCode.ROLE_TOO_LOW: status.HTTP_403_FORBIDDEN,
    ReviewErrorCode.OVER_LIMIT: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ReviewErrorCode.INVALID_AMOUNT: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ReviewErrorCode.REASON_REQUIRED: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def create_app(state):
    """Create the API around a prepared state.

    Args:
        state: the stores and services to serve (AppState).
    Returns:
        FastAPI: the application; the state is kept in `app.state.claims`.
    """
    @asynccontextmanager
    async def lifespan(app):
        """Close the database connections when the server stops."""
        yield
        if state.database is not None:
            state.database.close()

    app = FastAPI(title="Claims agent API", lifespan=lifespan)
    app.state.claims = state
    app.add_middleware(ErrorAnswerMiddleware)  # added before CORS, so the CORS headers are put on its answers too
    origins = [o.strip() for o in os.environ.get(ENV_CORS_ORIGINS, DEFAULT_CORS_ORIGINS).split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    for module in (routes_system, routes_accounts, routes_claims, routes_stream, routes_proposals, routes_dashboard, routes_copilot, routes_customer):
        app.include_router(module.router)

    @app.exception_handler(ReviewError)
    def review_error_handler(request: Request, error: ReviewError):
        """Turn a refused review action into a 4xx answer that names the reason."""
        return JSONResponse(status_code=REVIEW_ERROR_STATUS[error.code], content={"code": str(error.code), "message": error.message})

    return app
