# Architecture

Data only ever moves **down**: nothing below a layer can change the layer above it. Every number on the dashboard
can be traced back to raw rows, and `reconcile.py` checks that it still adds up at every layer.

## The observational pipeline

```mermaid
flowchart TD
    gen["generate_synthetic.py<br/>NumPy, seed 20261124"] -->|"Parquet + manifest.json"| raw[("data/raw/synthetic/<br/>raw_events, raw_event_items")]
    raw --> stg["staging<br/>stg_events, stg_event_items<br/>(types, names; bad rows kept)"]
    stg --> int["intermediate<br/>int_events_flagged (row_status)<br/>int_session_events, int_session_funnel"]
    int --> fct["facts<br/>fct_sessions, fct_orders, fct_order_items"]
    fct --> marts["marts<br/>mart_daily_performance, mart_funnel,<br/>mart_purchase_cohorts, mart_product_performance,<br/>mart_channel_performance"]
    int --> qs["quality_summary<br/>(structural = error, tolerated = warn)"]
    seed[/"seed: channel_mapping_simplified.csv"/] --> fct
    marts --> api["FastAPI /api/v1<br/>read_only=True, one connection per request"]
    qs --> api
    api --> web["React dashboard<br/>TanStack Query + Recharts"]
    raw -.->|"counts + revenue"| rec{{"reconcile.py<br/>manifest → raw → staging → facts → marts"}}
    marts -.-> rec

    subgraph wh ["data/warehouse/synthetic.duckdb (built by dbt build)"]
        stg
        int
        fct
        marts
        qs
    end
```

| Layer | What happens there | Tests |
|---|---|---|
| raw | Parquet files exactly as the generator wrote them, plus `manifest.json` (row counts, planted problems) | pytest: same seed → identical bytes; manifest = Parquet |
| staging | Rename and type columns. Deliberately invalid rows are **kept** | dbt tests with `severity: warn` for the planted problems |
| intermediate | Every raw row gets a `row_status` (kept, duplicate, missing id, …); sessions and the **strict** funnel | dbt unit test: checkout before cart does not advance |
| facts | One row per session / order / order item, documented grain | `unique` / `not_null` / relationships = error |
| marts | Additive counts and sums at day × device × channel grain (ratios are computed later, never summed) | cohort unit tests, grain tests |
| quality | `quality_summary`: one row per check, compared with the manifest | a wrong count fails the build |
| API | Fixed, parameterized SQL over the marts; validated filters; unknown params → 422 | pytest: every endpoint equals independent SQL on the facts |
| dashboard | Only reads the API; every request goes through `paramsFor()` | Vitest + React Testing Library |

## The experiment path (kept separate)

The A/B test has its own generator, its own seed, its own raw folder and its own dbt models. It is built into the same
DuckDB file, but no observational model reads it, and tests prove the user ids (`exp_…` vs `usr_…`) never mix.

```mermaid
flowchart TD
    egen["generate_experiment.py<br/>seed 20261201, 50/50 coin flip per user"] -->|"Parquet + manifest.json"| eraw[("data/raw/experiment/<br/>experiment_assignments, experiment_events")]
    eraw --> estg["stg_experiment_assignments<br/>stg_experiment_events"]
    estg --> eint["int_experiment_users<br/>(converted within 7 days of assignment)"]
    eint --> emart["mart_experiment_results<br/>rates, lift, 95% CI, sample ratio"]
    emart --> eapi["GET /api/v1/experiments/checkout_button_test"]
    eapi --> epage["Experiment page<br/>(permanent 'synthetic' banner)"]
    emart -.-> qs2["quality_summary row:<br/>experiment_sample_ratio"]
```

## The Docker services

```mermaid
flowchart LR
    subgraph compose ["docker compose up --build"]
        pipeline["pipeline (one-shot)<br/>poe pipeline:<br/>generate → generate-experiment<br/>→ dbt build → reconcile"]
        vol[("named volume<br/>warehouse")]
        api["api<br/>uvicorn :8000<br/>volume mounted read-only"]
        web["web<br/>nginx :8080<br/>built dashboard + /api proxy"]
    end
    pipeline -->|writes| vol
    vol -->|read-only| api
    pipeline -.->|"exited successfully → start"| api
    api -.->|"healthy → start"| web
    web -->|"/api/..."| api
    browser(["browser<br/>http://localhost:8080"]) --> web
```

`pipeline` and `api` share one Python image (`backend/Dockerfile`); `web` is built from `frontend/Dockerfile`
(Node builds the dashboard, then nginx serves it). If the pipeline fails (a dbt test or a reconcile check), the API
and the dashboard never start, so a broken warehouse is never served.
