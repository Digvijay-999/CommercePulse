"""Generate a deterministic synthetic A/B test (experiment `checkout_button_test`).

A separate dataset from the observational events: its own seed, its own folder (data/raw/experiment/) and its own
user ids (`exp_000001`, never `usr_...`). It never reads or writes data/raw/synthetic/.

Each user is assigned to `control` or `treatment` by a fair coin flip (user-level random assignment, 50/50 on
average). Treatment has a known, higher chance to buy: TRUE_CONVERSION_RATE below. Writes:
    experiment_assignments.parquet  one row per user: who got which variant, when
    experiment_events.parquet       one row per purchase by an assigned user (some buy twice)
    manifest.json                   counts + the true rates, so dbt and the tests can check everything

Same --seed and options -> byte-identical Parquet files. Only manifest.json's generated_at changes.

Run from the repo root:
    uv run python data_pipeline/bootstrap/generate_experiment.py --help
"""

import argparse
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT_ID = "checkout_button_test"
DEFAULT_SEED = 20261201  # not the observational seed (20261124)
VARIANTS = ("control", "treatment")
# The truth the analysis should find: treatment converts 2 percentage points (20%) better.
TRUE_CONVERSION_RATE = {"control": 0.10, "treatment": 0.12}
SHARE_BUYING_TWICE = 0.15  # of converted users; they still count as ONE conversion

US_PER_SECOND = 1_000_000
US_PER_DAY = 86_400 * US_PER_SECOND
CONVERSION_WINDOW_DAYS = 7  # every purchase happens within 7 days after assignment


def make_experiment(rng, n_users, start, days):
    """Return (assignments, events) as dicts of NumPy arrays, both sorted (deterministic order)."""
    start_us = (start - date(1970, 1, 1)).days * US_PER_DAY
    users = np.arange(1, n_users + 1)
    is_treatment = rng.random(n_users) < 0.5  # the coin flip: random, independent of anything about the user
    # Assignment time anywhere in the window, whole seconds.
    assigned_at = start_us + rng.integers(0, days * 86_400, n_users) * US_PER_SECOND
    rate = np.where(is_treatment, TRUE_CONVERSION_RATE["treatment"], TRUE_CONVERSION_RATE["control"])
    converted = rng.random(n_users) < rate

    # First purchase 10 minutes to 7 days after assignment; some buyers come back once more.
    buyers = np.flatnonzero(converted)
    window_s = CONVERSION_WINDOW_DAYS * 86_400
    first = assigned_at[buyers] + rng.integers(600, window_s // 2, len(buyers)) * US_PER_SECOND
    again = buyers[rng.random(len(buyers)) < SHARE_BUYING_TWICE]
    second = assigned_at[again] + rng.integers(window_s // 2, window_s, len(again)) * US_PER_SECOND
    ev_user = np.concatenate([buyers, again])
    ev_time = np.concatenate([first, second])
    order = np.lexsort((ev_user, ev_time))  # by time, then user
    ev_user, ev_time = ev_user[order], ev_time[order]

    assignments = {"user": users, "is_treatment": is_treatment, "assigned_at": assigned_at}
    events = {"user": users[ev_user], "event_timestamp": ev_time}
    return assignments, events, converted


def write_parquet(assignments, events, out):
    n_a, n_e = len(assignments["user"]), len(events["user"])

    def user_id(ids):
        return pa.array([f"exp_{u:06d}" for u in ids], pa.string())

    def ts(values):
        return pa.array(values, pa.timestamp("us", tz="UTC"))

    assignments_table = pa.table(
        {
            "experiment_id": pa.array([EXPERIMENT_ID] * n_a, pa.string()),
            "user_id": user_id(assignments["user"]),
            "variant": pa.array([VARIANTS[int(t)] for t in assignments["is_treatment"]], pa.string()),
            "assigned_at": ts(assignments["assigned_at"]),
        }
    )
    events_table = pa.table(
        {
            "event_id": pa.array([f"exp_evt_{i:07d}" for i in range(1, n_e + 1)], pa.string()),
            "experiment_id": pa.array([EXPERIMENT_ID] * n_e, pa.string()),
            "user_id": user_id(events["user"]),
            "event_timestamp": ts(events["event_timestamp"]),
            "event_name": pa.array(["purchase"] * n_e, pa.string()),
        }
    )
    pq.write_table(assignments_table, out / "experiment_assignments.parquet")
    pq.write_table(events_table, out / "experiment_events.parquet")
    return {"experiment_assignments.parquet": n_a, "experiment_events.parquet": n_e}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Generate a deterministic synthetic A/B test.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default: %(default)s)")
    parser.add_argument("--users", type=int, default=20_000, help="users in the experiment (default: %(default)s)")
    parser.add_argument("--days", type=int, default=28, help="days users are assigned on (default: %(default)s)")
    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        default=date(2026, 10, 1),
        help="first assignment day, YYYY-MM-DD (default: %(default)s)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "data" / "raw" / "experiment",
        help="output folder (default: data/raw/experiment)",
    )
    args = parser.parse_args(argv)
    if args.seed < 0 or args.users < 2 or args.days < 1:
        parser.error("--seed must be >= 0, --users >= 2, --days >= 1")
    return args


def main(argv=None):
    args = parse_args(argv)
    rng = np.random.default_rng(args.seed)  # the ONLY source of randomness
    assignments, events, converted = make_experiment(rng, args.users, args.start_date, args.days)

    args.out.mkdir(parents=True, exist_ok=True)
    row_counts = write_parquet(assignments, events, args.out)
    t = assignments["is_treatment"]
    arms = {
        "control": {"users": int((~t).sum()), "converted_users": int((converted & ~t).sum())},
        "treatment": {"users": int(t.sum()), "converted_users": int((converted & t).sum())},
    }
    manifest = {
        "source": "experiment",
        "experiment_id": EXPERIMENT_ID,
        "seed": args.seed,
        "start_date": args.start_date.isoformat(),
        "end_date": (args.start_date + timedelta(days=args.days - 1)).isoformat(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),  # only field that varies
        "parameters": {"users": args.users, "days": args.days, "conversion_window_days": CONVERSION_WINDOW_DAYS},
        "true_conversion_rate": TRUE_CONVERSION_RATE,
        "row_counts": row_counts,
        "arms": arms,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {args.out}")
    for file, rows in row_counts.items():
        print(f"  {file}: {rows:,} rows")
    for arm, v in arms.items():
        print(
            f"  {arm}: {v['users']:,} users, {v['converted_users']:,} converted "
            f"({v['converted_users'] / max(v['users'], 1):.2%}; true rate {TRUE_CONVERSION_RATE[arm]:.0%})"
        )


if __name__ == "__main__":
    main()
