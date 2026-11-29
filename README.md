# CommercePulse

Retail event analytics portfolio project. It turns raw e-commerce events (page views,
add-to-carts, checkouts, purchases) into tested, trustworthy business metrics.

```
synthetic events (Python + NumPy) → Parquet + manifest.json → DuckDB + dbt models and tests
→ read-only FastAPI → React dashboard
```

The full plan is in [docs/project-brief.md](docs/project-brief.md). Column meanings are in
[docs/data-dictionary.md](docs/data-dictionary.md).

**Status:** Phase 5 (dashboard): a React + TypeScript dashboard in `frontend/` shows every view, driven
only by the API. Phase 4 (read-only API): FastAPI serves the tested marts under `/api/v1` with validated
filters; tests prove every number equals independent SQL. Phase 3 built the marts
([docs/metric-definitions.md](docs/metric-definitions.md)), `quality_summary` and reconciliation.

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and every package for you.
These commands work in PowerShell, from anywhere inside the repo.

```sh
uv sync              # install Python 3.12 + packages (from uv.lock)
uv run poe refresh   # generate data -> build + test dbt models -> reconcile -> run pytest
uv run poe generate  # write data/raw/synthetic/*.parquet + manifest.json
uv run poe build     # dbt build: models + tests into data/warehouse/synthetic.duckdb
uv run poe reconcile # counts + revenue at every layer, PASS/FAIL table (exit code 1 on a mismatch)
uv run poe test      # pytest: generator, raw-vs-warehouse reconciliation, API tests
uv run poe api       # start the API on http://localhost:8000 (interactive docs: /docs)
uv run poe web       # start the dashboard on http://localhost:5173 (see below)
uv run poe docs      # dbt docs -> open data_pipeline/dbt/target/static_index.html in a browser
uv run poe peek      # raw event counts by event_name
uv run poe           # list all tasks
```

Extra words are passed on: `uv run poe generate --seed 1`, `uv run poe build --select fct_orders`.
Generator options: `--seed` (default 20261124), `--users` (20000), `--sessions` (120000),
`--days` (180), `--start-date` (2026-05-01), `--out` (data/raw/synthetic).

`COMMERCEPULSE_SOURCE` (`synthetic` or `ga4`, default `synthetic`) picks which source dbt builds.
Each source has its own raw folder and its own DuckDB file. They never mix.

Plain `dbt` works from the repo root (`uv run dbt test --project-dir data_pipeline/dbt --profiles-dir data_pipeline/dbt`)
or from `data_pipeline/dbt` (`uv run dbt test`): the paths in `profiles.yml` and `_sources.yml` start from
the folder that holds `profiles.yml`, not from the folder you are in. `.vscode/settings.json` points the
Power User for dbt extension at the `.venv` Python and that `profiles.yml`.

## How to run the dashboard

You need [Node.js](https://nodejs.org/) 20.19+ or 22.12+ (checked with 24.21). Once, install the frontend packages:

```sh
cd frontend
npm install
cd ..
```

Then use **two terminals** (both from the repo root, after `uv run poe refresh` built a warehouse):

```sh
# terminal 1: the API
uv run poe api
# terminal 2: the dashboard
uv run poe web
```

Open http://localhost:5173. The filters (dates, device, channel, and on Products also category, sort and page)
are in the URL, so copying the link shares the exact view. The header always shows the source.

Frontend commands (run inside `frontend/`):

```sh
npm run dev      # same as `uv run poe web`
npm run build    # type-check (strict TypeScript) + production build into frontend/dist
npm test         # Vitest + React Testing Library
npm run gen:api  # regenerate src/api/schema.d.ts from http://localhost:8000/openapi.json (API must be running)
```

Run `npm run gen:api` after changing the API's responses or parameters, then `npm run build`: TypeScript points at
every place the dashboard no longer matches. The API URL comes from `VITE_API_BASE_URL` (default
`http://localhost:8000`; copy `frontend/.env.example` to `frontend/.env.local` to change it). The API only allows
browser calls from `http://localhost:5173` (CORS).

## API

Read-only, under `http://localhost:8000/api/v1`. Start it with `uv run poe api` (needs a built warehouse);
`/docs` lists every endpoint with examples.

| Endpoint | Returns |
|---|---|
| `GET /overview` | KPI cards (sessions, users, orders, revenue, AOV, conversion) + daily trend |
| `GET /funnel` | Strict funnel steps and step rates |
| `GET /cohorts` | Cohort cells; incomplete cells have `is_complete: false` and null rates (never 0) |
| `GET /products` | Product table: `page`, `page_size` (≤ 100), `sort` (fixed list), `order` (`asc`/`desc`) |
| `GET /channels` | Channel table |
| `GET /experiments/{id}` | Stub: "available in Phase 6" |
| `GET /metadata` | Source, date coverage, last refresh, metric version, allowed filter values |
| `GET /quality` | `quality_summary`: one row per check (type, severity, rows affected, expected, status). Takes no parameters |
| `GET /health/ready` | 200 when the warehouse can be read, else 503 |

- Filters: `start_date`, `end_date` (YYYY-MM-DD, inside the coverage, default = all), `device`, `channel`;
  `category` on `/products` only. Allowed values come from the warehouse (see `/metadata`).
  On `/cohorts` the dates pick cohorts (first-order month overlapping the range); each cohort's later
  months are always shown up to the end of the data.
- **Unknown query parameters return 422** (the filter model uses `extra="forbid"`). So the dashboard
  (Phase 5) must only send the filters each endpoint accepts: e.g. `category` only to `/products`.
- Invalid input returns 422 with a readable `message`. A missing, half-built or locked warehouse returns 503.
- Every response (errors too) includes `source` and `metric_version`. Revenue and AOV are rounded to
  2 decimals, rates to 4, following [docs/metric-definitions.md](docs/metric-definitions.md).
- The API opens DuckDB with `read_only=True`, one short connection per request, and binds every value as a
  SQL parameter. CORS allows only the Vite dev server (`http://localhost:5173`).
- Settings: `COMMERCEPULSE_SOURCE` picks `data/warehouse/<source>.duckdb`; `COMMERCEPULSE_WAREHOUSE_PATH`
  overrides the file.

## Layout

| Folder | What's in it |
|---|---|
| `data_pipeline/bootstrap/` | Synthetic data generator |
| `data_pipeline/dbt/` | dbt project (DuckDB): staging → intermediate → facts → marts, quality_summary, seeds |
| `data_pipeline/checks/` | `reconcile.py`: manifest -> raw -> staging -> intermediate -> facts -> marts |
| `data_pipeline/scripts/` | Small helper scripts (`peek.py`) |
| `data_pipeline/tests/` | pytest tests (generator, reconciliation) |
| `backend/app/` | FastAPI app: `config`, `db` (read-only connection), `filters`, `schemas`, `routes`, `main` |
| `backend/tests/` | API tests (numbers vs independent SQL, 422s, read-only, 503) |
| `docs/` | Brief, data dictionary, metric definitions, learning log |
| `frontend/` | React dashboard: `src/api` (generated types, fetch helper, `paramsFor`), `src/pages`, `src/components` |
| `data/` | Generated files (not committed) |
