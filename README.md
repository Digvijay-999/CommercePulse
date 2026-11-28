# CommercePulse

Retail event analytics portfolio project. It turns raw e-commerce events (page views,
add-to-carts, checkouts, purchases) into tested, trustworthy business metrics.

```
synthetic events (Python + NumPy) → Parquet + manifest.json → DuckDB + dbt models and tests
→ (later phases) read-only FastAPI → React dashboard
```

The full plan is in [docs/project-brief.md](docs/project-brief.md). Column meanings are in
[docs/data-dictionary.md](docs/data-dictionary.md).

**Status:** Phase 3 (quality checks and marts): tested marts for every business metric
([docs/metric-definitions.md](docs/metric-definitions.md)), a `quality_summary` table that separates
pipeline failures from tolerated source quirks, and layer-by-layer reconciliation (`uv run poe reconcile`).

## Run it

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.12 and every package for you.
These commands work in PowerShell, from anywhere inside the repo.

```sh
uv sync              # install Python 3.12 + packages (from uv.lock)
uv run poe refresh   # generate data -> build + test dbt models -> reconcile -> run pytest
uv run poe generate  # write data/raw/synthetic/*.parquet + manifest.json
uv run poe build     # dbt build: models + tests into data/warehouse/synthetic.duckdb
uv run poe reconcile # counts + revenue at every layer, PASS/FAIL table (exit code 1 on a mismatch)
uv run poe test      # pytest: generator tests + raw-vs-warehouse reconciliation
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

## Layout

| Folder | What's in it |
|---|---|
| `data_pipeline/bootstrap/` | Synthetic data generator |
| `data_pipeline/dbt/` | dbt project (DuckDB): staging → intermediate → facts → marts, quality_summary, seeds |
| `data_pipeline/checks/` | `reconcile.py`: manifest -> raw -> staging -> intermediate -> facts -> marts |
| `data_pipeline/scripts/` | Small helper scripts (`peek.py`) |
| `data_pipeline/tests/` | pytest tests (generator, reconciliation) |
| `docs/` | Brief, data dictionary, metric definitions, learning log |
| `backend/`, `frontend/` | Empty until later phases |
| `data/` | Generated files (not committed) |
