"""Quick look at the raw data: how many events of each event_name.

Reads data/raw/<COMMERCEPULSE_SOURCE>/raw_events.parquet (default source: synthetic).
Run from anywhere in the repo:  uv run poe peek
"""

import os
import sys
from pathlib import Path

import duckdb

source = os.environ.get("COMMERCEPULSE_SOURCE", "synthetic")
path = Path(__file__).resolve().parents[2] / "data" / "raw" / source / "raw_events.parquet"
if not path.exists():
    sys.exit(f"No raw data at {path}. Run: uv run poe generate")

events = duckdb.read_parquet(path.as_posix())
events.aggregate("event_name, count(*) as events", "event_name").order("events desc").show()
print(f"Total raw event rows: {len(events):,}")
