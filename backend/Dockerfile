# One Python image for two compose services: `pipeline` (generate -> dbt build -> reconcile) and `api` (FastAPI).
# Build context is the repo root (see compose.yaml), because the image needs pyproject.toml, uv.lock,
# data_pipeline/ and backend/. Versions are pinned so a rebuild next year gives the same image.
FROM ghcr.io/astral-sh/uv:0.13.7 AS uv

FROM python:3.12.16-slim-trixie
COPY --from=uv /uv /usr/local/bin/uv

# Use the image's Python (never download one), copy files instead of hard-linking, and put the venv first on PATH
# so `poe`, `dbt` and `uvicorn` are plain commands.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app
# Dependencies first: this layer is only rebuilt when pyproject.toml or uv.lock change, not on every code edit.
# Includes the dev group because the pipeline runs through poe (`poe pipeline`), the same command as locally.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY data_pipeline data_pipeline
COPY backend backend

# Don't run as root. data/ is where the named volume is mounted; a new volume copies this folder's owner.
# Only the folders written at runtime change owner (chown -R on the venv would copy it into a second layer).
RUN useradd --create-home app && mkdir -p data && chown -R app data data_pipeline/dbt
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
