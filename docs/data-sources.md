# Data sources

CommercePulse runs entirely on **synthetic data**, made by two generators in `data_pipeline/bootstrap/`. Nothing
comes from a real shop, and no cloud account is needed. All numbers below are from the `manifest.json` files written
by the default runs.

> **GA4 import is not included.** The pipeline has a `COMMERCEPULSE_SOURCE` switch (`synthetic` or `ga4`) with its
> own raw folder and warehouse file per source, so a GA4 importer could be added later without touching the
> synthetic data. No GA4 importer was built.

## 1. Synthetic observational data (`data/raw/synthetic/`)

**What it is:** e-commerce event logs as an analytics tool would collect them: sessions with page views,
product views, add-to-carts, checkouts and purchases, written to the raw data contract in
[project-brief.md](project-brief.md) section 5.

| | Default |
|---|---|
| Generator | `data_pipeline/bootstrap/generate_synthetic.py` (`uv run poe generate`) |
| Seed | `20261124` |
| Date range | 2026-05-01 to 2026-10-27 (180 days, UTC) |
| Size | 20,000 users, 120,000 sessions → 552,621 `raw_events` rows, 195,521 `raw_event_items` rows |
| Files | `raw_events.parquet`, `raw_event_items.parquet`, `manifest.json` |
| Options | `--seed`, `--users`, `--sessions`, `--days`, `--start-date`, `--out` |

**How it's generated:** pure Python + NumPy with one seeded random generator.
1. Users get a usual device (desktop 42%, mobile 50%, tablet 8%) and a country.
2. Sessions are spread over the days with weekday and hour-of-day weights, and get a traffic source/medium
   (Google organic, direct, paid search, newsletter, Facebook ads, a referral blog, …).
3. Each session walks the funnel with fixed chances: views a product 62%, adds to cart 17% (times a device
   multiplier: desktop 1.25, mobile 0.80, tablet 1.0, and a channel multiplier: 0.7 to 1.5), starts checkout 55%,
   purchases 62%. A purchase's `purchase_revenue` is the sum of its items' `item_revenue`.
4. A small, **known** set of problems is planted on purpose and counted in the manifest, so the quality checks
   can prove they find every one of them:

| Planted problem | Rows | What the pipeline does |
|---|---|---|
| `missing_session_id` | 20 | excluded, counted in `quality_summary` |
| `unknown_event_name` (`add_to_wishlist`) | 30 | excluded, counted |
| `duplicate_event_id` (exact copies, 5 of them purchases) | 25 | one copy kept, counted (would double revenue) |
| `purchase_missing_transaction_id` | 10 | kept as orders with a fallback order id, counted |
| `negative_price` (on product views only) | 15 | kept in staging, counted |
| out-of-order sessions (checkout 0.5 s before cart), valid data | 20 (13 with a purchase) | kept; they do **not** advance in the strict funnel |

5. Rows are sorted before writing, and no wall-clock time goes into the data, so **the same seed gives
   byte-identical Parquet files** (with the NumPy and PyArrow versions locked in `uv.lock`). Only
   `manifest.json`'s `generated_at` changes between runs.

**Limits (what this data can't tell you):**
- The patterns are the generator's settings. Mobile converting worse than desktop, for example, comes out of the
  data because it was put in. The data shows that the pipeline measures correctly, not how real shoppers behave.
- Behaviour is stationary: no seasonality beyond weekday/hour weights, no promotions, no price changes, no returns
  or refunds, a single currency (USD).
- Users don't change over time (no churn model); repeat purchases come from the same fixed chances.
- Observational data: differences between groups are **not** cause and effect.

## 2. Synthetic experiment (`data/raw/experiment/`)

**What it is:** a simulated A/B test, `checkout_button_test`: users are randomly shown the old (control) or a
new (treatment) checkout button, and we measure who buys within 7 days.

| | Default |
|---|---|
| Generator | `data_pipeline/bootstrap/generate_experiment.py` (`uv run poe generate-experiment`) |
| Seed | `20261201` (different from the observational seed) |
| Date range | assignments from 2026-10-01 over 28 days; purchases up to 7 days later (manifest end date 2026-10-28) |
| Size | 20,000 users (9,965 control, 10,035 treatment) → 20,000 assignment rows, 2,539 purchase rows |
| Files | `experiment_assignments.parquet`, `experiment_events.parquet`, `manifest.json` |
| User ids | `exp_000001` … (the observational data uses `usr_…`; tests prove they never mix) |

**How it's generated:** each user gets a fair coin flip (user-level random assignment). The true chance to buy is
**planted**: 10% for control and 12% for treatment (+2 percentage points, +20% relative). 15% of buyers buy twice,
but a user still counts as one conversion. The manifest records the true rates and the per-arm counts, so dbt and
the tests can check the analysis gets them back.

**Limits:**
- The effect is planted, so the experiment shows that the **analysis method** works (rates, lift, 95% confidence
  interval, sample-ratio check), not that a real button works.
- One metric, one comparison, a fixed sample size, read once at the end. No sequential testing, no novelty
  effects, no interaction with the observational data.
- It is not linked to the observational sessions: it has its own users and its own models in `models/experiment/`.
