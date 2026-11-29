"""The FastAPI app: routes under /api/v1, CORS for the Vite dev server, errors that still carry source + metric_version.

Start it with:  uv run poe api   (then open http://localhost:8000/docs)
"""

import duckdb
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app import config
from app.routes import router

app = FastAPI(
    title="CommercePulse API",
    version=config.METRIC_VERSION,
    description=(
        "Read-only retail analytics API over the dbt marts. Every response includes `source` and "
        "`metric_version` (see docs/metric-definitions.md). Invalid input returns 422."
    ),
)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET"])
app.include_router(router, prefix="/api/v1")


def _envelope(**body) -> dict:
    return {"source": config.SOURCE, "metric_version": config.METRIC_VERSION, **body}


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{k: e[k] for k in ("type", "loc", "msg", "input") if k in e} for e in exc.errors()]
    message = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in errors)
    return JSONResponse(_envelope(message=message, detail=errors), status_code=422)


@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(_envelope(message=str(exc.detail), detail=exc.detail), status_code=exc.status_code)


@app.exception_handler(duckdb.CatalogException)  # a table is missing
@app.exception_handler(duckdb.BinderException)  # a column is missing
def incomplete_warehouse(request: Request, exc: duckdb.Error) -> JSONResponse:
    # The warehouse is half-built or from an older phase.
    message = f"Warehouse is incomplete, rebuild it with: uv run poe build ({exc})"
    return JSONResponse(_envelope(message=message, detail=message), status_code=503)


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Last resort: a bug still answers JSON with the envelope instead of plain text (details stay in the server log).
    return JSONResponse(_envelope(message="Internal server error", detail="Internal server error"), status_code=500)
