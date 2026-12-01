# CommercePulse

Retail event analytics portfolio project. It turns raw e-commerce events (page views,
add-to-carts, checkouts, purchases) into tested, trustworthy business metrics.

```
synthetic events (Python + NumPy) → Parquet + manifest.json → DuckDB + dbt models and tests
→ read-only FastAPI → React dashboard
```

The full plan is in [docs/project-brief.md](docs/project-brief.md). Column meanings are in
[docs/data-dictionary.md](docs/data-dictionary.md).

**Status:** Phase 6: a synthetic A/B test (`checkout_button_test`) with conversion per arm, lift and an honest 95%
confidence interval, shown on the Experiment page; the whole stack runs with `docker compose up`.
Phase 5 (dashboard): a React + TypeScript dashboard in `frontend/` shows every view, driven
only by the API. Phase 4 (read-only API): FastAPI serves the tested marts under `/api/v1` with validated
filters; tests prove every number equals independent SQL. Phase 3 built the marts
([docs/metric-definitions.md](docs/metric-definitions.md)), `quality_summary` and reconciliation.

## Quickstart

**Option A: only Docker** (nothing else to install). Start Docker Desktop, then in the repo folder:

```sh
docker compose up --build
```

The first run builds the images (a few minutes), then a one-shot `pipeline` container generates the data, builds and
tests every dbt model and reconciles the numbers (about a minute). When it has finished, the API starts, and then the
dashboard. Open **http://localhost:8080**. Stop with Ctrl+C. `docker compose down` removes the containers, and
`docker compose down -v` also deletes the data volume (the next `up` makes fresh data either way). With uv installed,
`uv run poe up` / `uv run poe down` do the same.

| Service | What it does |
|---|---|
| `pipeline` | Runs `poe pipeline` (generate → generate-experiment → dbt build → reconcile) into the named volume `warehouse`, then exits. If it fails, nothing else starts. |
| `api` | FastAPI, starts only after the pipeline exited successfully, mounts the volume **read-only**. No port of its own. |
| `web` | nginx serves the built dashboard and forwards `/api/...` to `api` (same origin, so no CORS). Port 8080 (`WEB_PORT` changes it). |

The API is also reachable through nginx, e.g. http://localhost:8080/api/v1/experiments/checkout_button_test.

**Option B: local** (for development): needs [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) 20.19+/22.12+.

```sh
uv sync                                   # Python 3.12 + packages
cd frontend; npm install; cd ..           # dashboard packages (once)
uv run poe refresh                        # generate -> build -> reconcile -> all tests
uv run poe api                            # terminal 1: API on http://localhost:8000
uv run poe web                            # terminal 2: dashboard on http://localhost:5173
```

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and every package for you.
These commands work in PowerShell, from anywhere inside the repo.

```sh
uv sync              # install Python 3.12 + packages (from uv.lock)
uv run poe refresh   # pipeline -> all tests (pytest + frontend tests)
uv run poe pipeline  # generate -> generate-experiment -> build -> reconcile (data only, no tests)
uv run poe generate  # write data/raw/synthetic/*.parquet + manifest.json
uv run poe generate-experiment  # write the A/B test to data/raw/experiment/ (own seed 20261201)
uv run poe build     # dbt build: models + tests into data/warehouse/synthetic.duckdb
uv run poe reconcile # counts + revenue at every layer, PASS/FAIL table (exit code 1 on a mismatch)
uv run poe test      # pytest (generators, reconciliation, API) + frontend tests (Vitest; needs npm install once)
uv run poe pytest    # only pytest;  uv run poe test-web: only the frontend tests
uv run poe api       # start the API on http://localhost:8000 (interactive docs: /docs)
uv run poe web       # start the dashboard on http://localhost:5173 (see below)
uv run poe docs      # dbt docs -> open data_pipeline/dbt/target/static_index.html in a browser
uv run poe peek      # raw event counts by event_name
uv run poe up        # Docker: build + start everything (http://localhost:8080);  uv run poe down: stop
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
| `GET /experiments/{id}` | Synthetic A/B test: users, conversions and rate per arm, absolute + relative lift, 95% CI, sample ratio, method. Unknown id: 404. Takes no parameters |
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

## Experiment (synthetic A/B test)

`checkout_button_test` is a **synthetic demonstration**, generated separately from the observational data (own
generator, own seed, own folder `data/raw/experiment/`, own dbt models in `models/experiment/`). Each user is put in
control or treatment by a coin flip; the generator plants a true effect of 10% → 12% conversion. The dashboard's
Experiment page shows both arms, the lift and the 95% confidence interval as a dot with a whisker next to a zero line.
Method and wording: [docs/metric-definitions.md](docs/metric-definitions.md#experiment-synthetic-ab-test). Tests
prove the numbers equal an independent Python calculation and that no experiment user ever appears in the
observational tables.

## Troubleshooting

| Problem | Fix |
|---|---|
| `failed to connect to the docker API ... dockerDesktopLinuxEngine` / `Cannot connect to the Docker daemon` | Docker Desktop isn't running. Start it, wait until it says "Engine running", try again. |
| `Bind for 0.0.0.0:8080 failed: port is already allocated` | Something else uses port 8080. PowerShell: `$env:WEB_PORT=8081; docker compose up`, then open http://localhost:8081. Find the culprit: `Get-NetTCPConnection -LocalPort 8080`. |
| Port 8000 or 5173 busy (local path) | An old `poe api` / `poe web` is still running in another terminal. Close it (Ctrl+C), or find it with `Get-NetTCPConnection -LocalPort 8000`. |
| `api` never starts, `pipeline exited with code 1` | The pipeline failed (a dbt test or reconcile). Read why: `docker compose logs pipeline`. |
| Dashboard says "Data is refreshing" (503) | Locally: a `dbt build` holds the warehouse file (Windows locks the whole file). Wait for it to finish. In Docker: run `docker compose up` again. |
| Old data in Docker after changing code | `docker compose down -v` then `docker compose up --build` (rebuilds images, fresh volume). |
| `dbt build` fails: `experiment_assignments.parquet` not found | The build also needs the experiment data: `uv run poe generate-experiment` (or use `uv run poe pipeline`, which runs everything in order). |
| `docker compose up` again while the stack runs: pipeline fails with "Could not set lock" | The running API holds the warehouse open while the pipeline tries to rewrite it. Run `docker compose down` first, then `up`. |
| `poe test` fails at `test-web` with "Cannot find module ... vitest" | Run `npm install` in `frontend/` once. |
| PowerShell shows red `NativeCommandError` text but the command worked | PowerShell colors anything a program writes to stderr. Check the exit code / the PASS lines, not the color. |
| Line-ending warnings (`LF will be replaced by CRLF`) | Harmless on Windows. Nothing in the Docker images depends on them (no shell scripts). |
| Docker is very slow, or files are "in use" | Keep the data in the named volume (as `compose.yaml` does); don't bind-mount Windows folders like `./data` into containers. |

## Layout

| Folder | What's in it |
|---|---|
| `data_pipeline/bootstrap/` | Synthetic data generator + experiment generator (`generate_experiment.py`) |
| `data_pipeline/dbt/` | dbt project (DuckDB): staging → intermediate → facts → marts, quality_summary, seeds; `models/experiment/` for the A/B test |
| `data_pipeline/checks/` | `reconcile.py`: manifest -> raw -> staging -> intermediate -> facts -> marts |
| `data_pipeline/scripts/` | Small helper scripts (`peek.py`) |
| `data_pipeline/tests/` | pytest tests (generator, reconciliation) |
| `backend/app/` | FastAPI app: `config`, `db` (read-only connection), `filters`, `schemas`, `routes`, `main` |
| `backend/tests/` | API tests (numbers vs independent SQL, 422s, read-only, 503) |
| `docs/` | Brief, data dictionary, metric definitions, learning log |
| `frontend/` | React dashboard: `src/api` (generated types, fetch helper, `paramsFor`), `src/pages`, `src/components` |
| `compose.yaml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` | Docker: pipeline → api → web |
| `data/` | Generated files (not committed) |
