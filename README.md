# CommercePulse

[![CI](https://github.com/Digvijay-999/CommercePulse/actions/workflows/ci.yml/badge.svg)](https://github.com/Digvijay-999/CommercePulse/actions/workflows/ci.yml)

**An end-to-end retail analytics project where every number on the dashboard can be traced back to raw rows.** A
deterministic generator writes half a million synthetic e-commerce events (with deliberately broken rows mixed in).
dbt on DuckDB turns them into tested facts and marts, a reconciliation script proves the counts and revenue still add
up at every layer, a read-only FastAPI serves the metrics, and a React dashboard shows them. A separate, randomized
A/B test shows how to report a lift with an honest confidence interval. One command runs it all: `docker compose up`.
CI checks it on Windows and Linux.

> All data is **synthetic** (generated, not from a real shop). See [docs/data-sources.md](docs/data-sources.md).

| Overview | Funnel | Cohorts |
|---|---|---|
| [![Overview](docs/screenshots/overview.png)](docs/screenshots/overview.png) | [![Funnel](docs/screenshots/funnel.png)](docs/screenshots/funnel.png) | [![Cohorts](docs/screenshots/cohorts.png)](docs/screenshots/cohorts.png) |
| **Products** | **Data Quality** | **Experiment** |
| [![Products](docs/screenshots/products.png)](docs/screenshots/products.png) | [![Data Quality](docs/screenshots/data-quality.png)](docs/screenshots/data-quality.png) | [![Experiment](docs/screenshots/experiment.png)](docs/screenshots/experiment.png) |

## Architecture

```mermaid
flowchart LR
    gen["Generator<br/>Python + NumPy<br/>fixed seed"] -->|"Parquet +<br/>manifest.json"| stg
    subgraph dbt ["dbt on DuckDB (one file per source)"]
        stg["staging"] --> int["intermediate<br/>row_status, strict funnel"] --> fct["facts<br/>sessions, orders, items"] --> marts["marts"]
        int --> qs["quality_summary"]
        egen_m["experiment models<br/>(separate)"]
    end
    egen["Experiment generator<br/>own seed"] -->|Parquet| egen_m
    marts --> api["FastAPI<br/>read-only"]
    qs --> api
    egen_m --> api
    api --> web["React dashboard"]
    rec{{"reconcile.py:<br/>manifest → raw → … → marts"}} -.- marts
```

More detail (every layer, the experiment path, the Docker services): [docs/architecture.md](docs/architecture.md).

## Key numbers (default run, seed `20261124`)

| | |
|---|---|
| Raw data | 552,621 events + 195,521 item rows, 180 days (2026-05-01 to 2026-10-27) |
| Metrics | 120,000 sessions · 20,000 users · 4,598 orders · $434,707.46 revenue · AOV $94.54 · 3.83% session conversion |
| Planted problems found | 100 invalid rows in 5 categories + 20 out-of-order sessions, each counted exactly (Data Quality page) |
| Experiment (planted +2.0 pp) | control 9.72% vs treatment 12.16%: **+2.43 pp, 95% CI +1.57 to +3.30 pp** |
| Checks | 121 dbt data tests + 5 dbt unit tests, 61 reconciliation checks, 90 pytest tests, 36 frontend tests |
| Runtime (measured on the author's Windows PC) | `uv run poe refresh` from an empty `data/` folder (generate → build → reconcile → all tests): **66 s** |
| CI | about 2 minutes per OS (Ubuntu 2m16s, Windows 1m59s) |

What the data shows (and why it's not a real-world claim): [docs/findings.md](docs/findings.md).

## What's tested, and how

| Layer | How it's checked |
|---|---|
| Generator | pytest: same seed → **byte-identical** Parquet; manifest counts = file counts; planted rows exactly as documented |
| dbt models | 121 data tests: keys, grain, relationships, accepted values. Structural problems = `error` (the build stops), planted source quirks = `warn` |
| dbt logic | 5 unit tests with hand-made inputs: checkout before cart doesn't advance the strict funnel; incomplete cohort months are null, not 0%; a 60/40 experiment split fails the sample-ratio check, 505/495 passes |
| Quality | `quality_summary` compares what it found with what the manifest says was planted: a wrong count fails the build |
| Reconciliation | `reconcile.py`: 61 checks of counts and revenue from manifest → raw → staging → intermediate → facts → marts, with a PASS/FAIL table |
| API | pytest: every endpoint's numbers equal independent SQL on the facts for several filter combinations; injection-style input → 422; the API can't write |
| Experiment | rates, lift and CI equal an independent Python calculation; no experiment user ever appears in the observational tables |
| Dashboard | Vitest + React Testing Library: formatting, date inputs, loading/error/empty states, incomplete cohorts hatched, experiment wording, the filter bar only where filters apply, parameters per endpoint |
| CI | GitHub Actions on **Windows and Ubuntu**: ruff, the whole pipeline, pytest, frontend tests + build, a check that the TypeScript API types match the API, `docker compose build` |

## Quickstart

### Option A: only Docker (nothing else to install)

Start Docker Desktop, then:

```sh
git clone https://github.com/Digvijay-999/CommercePulse.git
cd CommercePulse
docker compose up --build
```

The first run builds the images (several minutes, mostly downloads). A one-shot `pipeline` container then generates
the data, builds and tests every dbt model and reconciles the numbers. Only if that succeeds do the API and the
dashboard start. Open **http://localhost:8080**. Stop with Ctrl+C; `docker compose down -v` also deletes the data
volume.

| Service | What it does |
|---|---|
| `pipeline` | Runs `poe pipeline` (generate → generate-experiment → dbt build → reconcile) into the named volume `warehouse`, then exits. If it fails, nothing else starts. |
| `api` | FastAPI, starts after the pipeline succeeded, mounts the volume **read-only**. No port of its own. |
| `web` | nginx serves the built dashboard and forwards `/api/...` to `api` (same origin, no CORS). Port 8080 (`WEB_PORT` changes it). |

### Option B: local (for development)

Needs [uv](https://docs.astral.sh/uv/) (installs Python 3.12 and every package) and [Node.js](https://nodejs.org/)
20.19+ or 22.12+ (tested with 24). Works in PowerShell.

```sh
uv sync                                   # Python 3.12 + packages, exactly as in uv.lock
cd frontend; npm install; cd ..           # dashboard packages (once)
uv run poe refresh                        # generate -> build -> reconcile -> all tests
uv run poe api                            # terminal 1: API on http://localhost:8000 (docs: /docs)
uv run poe web                            # terminal 2: dashboard on http://localhost:5173
```

<details>
<summary>All commands</summary>

```sh
uv run poe refresh   # pipeline -> all tests (pytest + frontend tests)
uv run poe pipeline  # generate -> generate-experiment -> build -> reconcile (data only, no tests)
uv run poe generate  # write data/raw/synthetic/*.parquet + manifest.json (--seed, --users, --sessions, --days, --start-date, --out)
uv run poe generate-experiment  # write the A/B test to data/raw/experiment/ (own seed 20261201)
uv run poe build     # dbt build: models + tests into data/warehouse/synthetic.duckdb (extra args pass through: --select fct_orders)
uv run poe reconcile # counts + revenue at every layer, PASS/FAIL table (exit code 1 on a mismatch)
uv run poe test      # pytest + frontend tests;  poe pytest / poe test-web run one of them
uv run poe lint      # ruff check + format check (what CI runs);  poe fmt fixes and formats
uv run poe gen-api   # regenerate frontend/src/api/schema.d.ts from the API code (no server needed)
uv run poe check-api-schema  # fail if schema.d.ts doesn't match the API (CI runs this)
uv run poe docs      # dbt docs -> data_pipeline/dbt/target/static_index.html
uv run poe peek      # raw event counts by event_name
uv run poe up / down # docker compose up --build / docker compose down
# in frontend/: npm run dev | npm run build | npm test
```

Plain `dbt` also works from `data_pipeline/dbt` (`uv run dbt test`): `profiles.yml` and the sources build their paths
from the folder holding `profiles.yml`. `COMMERCEPULSE_SOURCE` (`synthetic`, default) picks the raw folder and warehouse
file; sources never mix.
</details>

## Tech stack

Python 3.12 (uv) · NumPy · PyArrow · DuckDB 1.5.5 · dbt-core + dbt-duckdb 1.11.1 · FastAPI + Pydantic · pytest ·
ruff · React 19 + TypeScript (strict) · Vite · TanStack Query · React Router · Recharts · Vitest + Testing Library ·
openapi-typescript · Docker Compose + nginx · GitHub Actions

## Design decisions

- **Read-only API.** DuckDB is opened with `read_only=True`, one short connection per request, and in Docker the
  data volume is mounted read-only. There are no write endpoints and no free-form SQL: fixed queries, every value bound
  as a parameter, filters checked against the values in the warehouse, unknown parameters → 422.
- **Non-additive metrics are never summed.** Marts store only additive pieces (sessions, converted sessions, orders,
  revenue). Ratios such as AOV and conversion are computed *after* summing (`sum(revenue) / sum(orders)`), never by
  averaging daily ratios. Users are counted distinct from the fact table, because they can't be added across days.
  Order revenue and item revenue are never added together. Rules: [docs/metric-definitions.md](docs/metric-definitions.md).
- **Strict funnel.** A step only counts if it happens after the previous step in the same session. A session that
  "checked out" before adding to cart doesn't advance, so the funnel can't overstate conversion.
- **Incomplete cohorts are not zero.** A cohort month that isn't fully in the data yet is `null` and hatched as
  "not observable yet", never shown as 0%.
- **Honest data quality.** Broken rows are kept in staging, flagged with a `row_status` and counted in
  `quality_summary`, never silently dropped. Pipeline bugs (duplicate keys, orphan items, count mismatches) fail the
  build; known source quirks warn and are reported with their counts.
- **The experiment is kept separate.** Own generator, seed, folder, user ids (`exp_…` vs `usr_…`) and dbt models.
  Only randomized data supports a cause-and-effect claim, so the observational pages never claim one. The Experiment
  page has a permanent "Synthetic demonstration" banner, states its method, and explains what a 95% interval does
  *not* mean.
- **Reproducible.** Same seed → byte-identical files; dependencies locked (`uv.lock`, `package-lock.json`); Docker
  base images pinned by version.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Cannot connect to the Docker daemon` / `dockerDesktopLinuxEngine` | Docker Desktop isn't running. Start it, wait for "Engine running", try again. |
| `Bind for 0.0.0.0:8080 failed: port is already allocated` | PowerShell: `$env:WEB_PORT=8081; docker compose up`, then open http://localhost:8081. |
| Docker build fails at `uv sync` with `failed to download https://github.com/dbt-labs/dbt/releases/...` | One dbt package downloads a file from GitHub's download server (`release-assets.githubusercontent.com`) while installing. Your network blocks or can't reach it: try another network or a VPN, then run the command again. |
| `api` never starts, `pipeline exited with code 1` | The pipeline failed (a dbt test or reconcile). Read why: `docker compose logs pipeline`. |
| `docker compose up` again while the stack runs: pipeline fails with "Could not set lock" | The running API holds the warehouse open. Run `docker compose down` first, then `up`. |
| Old data in Docker after changing code | `docker compose down -v`, then `docker compose up --build`. |
| Port 8000 or 5173 busy (local path) | An old `poe api` / `poe web` is still running. Stop it (Ctrl+C) or find it: `Get-NetTCPConnection -LocalPort 8000`. |
| Dashboard says "Data is refreshing" (503) | A `dbt build` holds the warehouse file (Windows locks it). Wait for it to finish. |
| `dbt build` fails: `experiment_assignments.parquet` not found | Run `uv run poe generate-experiment` first, or just `uv run poe pipeline`. |
| `poe test` fails at `test-web` with "Cannot find module ... vitest" | Run `npm install` in `frontend/` once. |
| PowerShell shows red `NativeCommandError` text but the command worked | PowerShell colors anything on stderr red. Check the exit code and the PASS lines. |

## Repository layout

| Path | What's in it |
|---|---|
| `data_pipeline/bootstrap/` | The two generators (observational + experiment) |
| `data_pipeline/dbt/` | dbt project: `staging/` → `intermediate/` → `marts/core/` (facts) → `marts/`, `quality/`, `experiment/`, seeds, tests |
| `data_pipeline/checks/reconcile.py` | Layer-by-layer reconciliation |
| `data_pipeline/tests/`, `backend/tests/` | pytest (generators, reconciliation, API vs SQL, experiment) |
| `backend/app/` | FastAPI app; `backend/scripts/export_openapi.py` writes the OpenAPI file without a server |
| `frontend/` | React dashboard (`src/api`, `src/pages`, `src/components`, `src/lib`; tests next to the code) |
| `compose.yaml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` | Docker stack |
| `.github/workflows/ci.yml` | CI on Windows + Ubuntu |
| `docs/` | [architecture](docs/architecture.md), [data sources](docs/data-sources.md), [findings](docs/findings.md), [metric definitions](docs/metric-definitions.md), [data dictionary](docs/data-dictionary.md), [project brief](docs/project-brief.md), [learning log](docs/learning-log.md) |

## License

[MIT](LICENSE)
