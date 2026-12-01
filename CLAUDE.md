# CommercePulse: instructions for Claude

## How to talk to me
- **Explain everything simply. I'm a beginner** with Python data tooling, DuckDB and dbt.
  After each step, say in plain language what you did and why.
- Only stop to ask when something is broken or the decision is genuinely mine.

## Project
Retail event analytics portfolio project:
synthetic e-commerce events → Parquet → DuckDB + dbt models and tests → read-only FastAPI → React dashboard,
plus a separate synthetic A/B test, Docker Compose and GitHub Actions CI. **Finished** (Phases 1–7); the GA4 importer
was never built (out of scope). The plan and the data contract are in `docs/project-brief.md`. Section 5 is the raw data
contract. Never invent or change the contract without asking.

## Fixed decisions (ask before changing any)
- Monorepo: `data_pipeline/`, `backend/`, `frontend/`, `docs/`.
- Python 3.12 managed with uv (`uv add`, commit `uv.lock`). Run everything via `uv run`.
- Generator: pure Python + NumPy, writes Parquet with PyArrow, default seed `20261124`.
  Same seed → byte-identical Parquet (no wall-clock time inside the data; rows sorted before writing).
- Default size ~20k users, ~120k sessions, 180 days (2026-05-01 to 2026-10-27), all tunable via CLI args.
- `COMMERCEPULSE_SOURCE` = `synthetic` (default) or `ga4`.
  Raw data → `data/raw/<source>/`, warehouse → `data/warehouse/<source>.duckdb`.
  One DuckDB file per source. Sources never mix.
- Deliberately invalid synthetic rows are kept in staging. dbt tests that they would break use
  `severity: warn`; `quality_summary` counts them against the manifest (a wrong count fails the build).
- No Makefile, by design: poe tasks in `pyproject.toml` replace it and work in PowerShell without `make`.
- Experiment (synthetic A/B test `checkout_button_test`): own generator + seed `20261201`, raw files in
  `data/raw/experiment/` (never in `data/raw/<source>/`), own dbt models in `models/experiment/`, built into the same
  warehouse file. User ids `exp_...` vs observational `usr_...`; tests prove they never mix.
- Docker: `compose.yaml` = `pipeline` (one-shot `poe pipeline` into named volume `warehouse`) → `api` (read-only
  volume) → `web` (nginx, proxies `/api`, port 8080). Base images pinned by version tag.
- Frontend: Vite + React + TypeScript (strict) in `frontend/`, npm (commit `package-lock.json`). TanStack Query,
  Recharts, React Router, plain CSS (`src/index.css`). Data only from the API. Every request goes through
  `paramsFor()` (`src/api/params.ts`) so an endpoint never gets a parameter it would 422 on.
  TypeScript stays on 5.x: openapi-typescript (`npm run gen:api`) needs TypeScript's JS API, which TS 7 dropped.
- Code quality: ruff (lint + format, config in `pyproject.toml`; `*.md` excluded so doc snippets stay as written).
  `npm run build` must stay warning-free: pages are lazy-loaded, React and Recharts are separate chunks (`vite.config.ts`).
- CI: `.github/workflows/ci.yml` on ubuntu-latest + windows-latest (lint, pipeline, pytest, frontend tests + build,
  `poe check-api-schema`; `docker compose build` on Linux only).
- API: FastAPI in `backend/app/`, read-only DuckDB, one connection per request. `METRIC_VERSION` lives in
  `backend/app/config.py` (a test checks it equals `docs/metric-definitions.md`). Unknown query params → 422.

## Folder map
| Path | What |
|---|---|
| `data_pipeline/bootstrap/generate_synthetic.py` | Synthetic data generator (writes Parquet + `manifest.json`) |
| `data_pipeline/bootstrap/generate_experiment.py` | Experiment generator (A/B test Parquet + manifest in `data/raw/experiment/`) |
| `data_pipeline/dbt/` | dbt project; `profiles.yml` lives here (not in `~/.dbt`) |
| `data_pipeline/dbt/models/staging/` | `_sources.yml`, staging models + their tests |
| `data_pipeline/dbt/models/intermediate/` | `int_events_flagged` (every raw row + `row_status`), `int_session_events` (kept rows), `int_session_funnel` (strict funnel per session + its unit test) |
| `data_pipeline/dbt/models/marts/core/` | `fct_sessions`, `fct_orders`, `fct_order_items` |
| `data_pipeline/dbt/models/marts/` | `mart_*` tables the API reads; `_marts.yml` has grain, aggregation rules, cohort unit tests |
| `data_pipeline/dbt/models/experiment/` | Experiment source, staging, `int_experiment_users`, `mart_experiment_results` (per-arm rates, lift, 95% CI, sample ratio) |
| `data_pipeline/dbt/models/quality/` | `quality_summary` (one row per check: structural = error, tolerated = warn) |
| `data_pipeline/dbt/seeds/` | `channel_mapping_simplified.csv` (source/medium → channel) |
| `data_pipeline/dbt/models/_column_docs.md` | Shared column descriptions (`{% docs %}` blocks used via `doc()`) |
| `data_pipeline/dbt/tests/` | Singular tests; `generic/` holds our own generic tests |
| `data_pipeline/checks/reconcile.py` | Layer-by-layer reconciliation (manifest → raw → … → marts) |
| `data_pipeline/scripts/` | Helper scripts (`peek.py`) |
| `data_pipeline/tests/` | pytest tests (generator, raw-vs-warehouse reconciliation) |
| `backend/app/` | FastAPI app: `config.py`, `db.py`, `filters.py` (shared filters + warehouse checks), `schemas.py`, `routes.py` (9 endpoints + SQL), `main.py` |
| `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `compose.yaml` | Docker stack (Python image shared by pipeline + api) |
| `backend/tests/` | API tests (pytest + TestClient; need a built warehouse) |
| `backend/scripts/export_openapi.py` | Writes `app.openapi()` to a file without a server (`poe gen-api` / `check-api-schema`) |
| `.github/workflows/ci.yml` | CI (Windows + Linux) |
| `frontend/` | Dashboard: `src/api/` (`schema.d.ts` generated, `client.ts`, `params.ts`, `useApi.ts`), `src/lib/` (format, URL filters, KPI definitions), `src/components/`, `src/pages/`; tests next to the code (`*.test.ts(x)`) |
| `docs/` | `project-brief.md`, `architecture.md` (Mermaid), `data-sources.md`, `findings.md`, `data-dictionary.md`, `metric-definitions.md`, `learning-log.md`, `screenshots/` |
| `data/` | Generated, gitignored: `raw/<source>/`, `raw/experiment/`, `warehouse/<source>.duckdb` |

## Common commands (poethepoet tasks in `pyproject.toml`; they work in PowerShell)
```sh
uv sync              # install everything from uv.lock
uv run poe refresh   # pipeline -> test
uv run poe pipeline  # generate -> generate-experiment -> build -> reconcile
uv run poe generate  # regenerate synthetic data (extra args pass through: --seed 1)
uv run poe build     # dbt build (models + tests); extra args pass through: --select fct_orders
uv run poe reconcile # counts + revenue at every layer, PASS/FAIL table, exit 1 on mismatch
uv run poe test      # pytest + frontend tests (pytest needs a built warehouse; test-web needs npm install)
uv run poe api       # uvicorn with reload on http://localhost:8000 (/docs)
uv run poe docs      # dbt docs generate --static -> data_pipeline/dbt/target/static_index.html
uv run poe web       # dashboard dev server on http://localhost:5173 (needs `npm install` in frontend/ once)
uv run poe peek      # raw event counts by event_name
uv run poe lint      # ruff check + ruff format --check (CI runs this);  uv run poe fmt: auto-fix + format
uv run poe gen-api   # regenerate frontend/src/api/schema.d.ts from the code (no server needed)
uv run poe check-api-schema  # gen-api, then fail if schema.d.ts changed (CI runs this)
uv run poe up / down # docker compose up --build / docker compose down (dashboard on http://localhost:8080)
# in frontend/: npm run build | npm test
```
poe always runs tasks from the repo root. Plain `dbt` also works from `data_pipeline/dbt` (that's how the
VS Code extension runs it): `profiles.yml` and `_sources.yml` build their paths from `flags.PROFILES_DIR`
(the folder holding `profiles.yml`) + `../..`, so they never depend on the current folder.

## Do not upgrade without checking
- **`dbt-duckdb==1.11.1` + `duckdb==1.5.5`** (pinned in `pyproject.toml`, locked in `uv.lock`).
  Why: dbt-duckdb 1.11.1 is the newest release (26 Oct 2026). Its package only says `duckdb>=1.0.0`,
  but its own test setup (`tox.ini`) and its MotherDuck extra pin **duckdb 1.5.5**.
  DuckDB 2.0 (21 Oct 2026) is only covered by their nightly "pre-release" CI job.
  So 1.5.5 is the version dbt-duckdb actually stands behind.
- Before upgrading either one, check dbt-duckdb's release notes and `tox.ini` for the DuckDB version
  they test against. Upgrade both together, then rerun the generator, `dbt build` and `pytest`.
- **numpy and pyarrow** (locked in `uv.lock`): "same seed → byte-identical Parquet" only holds with
  the locked versions. NumPy doesn't promise the same random numbers across versions, and every
  Parquet file records the PyArrow version that wrote it. After upgrading either one, expect
  different files for the same seed. That's fine, but say so in the commit.
- dbt-core (1.12.x, dbt Core v1) comes in through dbt-duckdb and is locked by `uv.lock`.
  dbt prints "dbt v2 is available". Ignore that until dbt-duckdb officially supports v2.
