# Build from the repository root: docker build -f backend/Dockerfile -t claims-backend .
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
# No download cache, or every library would be stored twice in the image
ENV UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1
# The code finds the data folder relative to itself, so the repository layout is kept
WORKDIR /app/backend
# Dependencies come first, so a code change does not download them again
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --locked --no-dev
COPY data/csv /app/data/csv
COPY data/guardrail_keywords.json /app/data/guardrail_keywords.json
# Files keep the permissions of the build machine, which may hide them from the server's user; only the cache is writable by it
RUN useradd --create-home app && mkdir -p /app/data/cache && chmod -R a+rX /app/data /app/backend/src && chown app /app/data/cache
USER app
EXPOSE 8000
# One process: the locks that keep two runs off one claim live in memory
CMD ["/app/backend/.venv/bin/uvicorn", "claims_agent.api.main:create_default_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
