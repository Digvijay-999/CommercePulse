"""Settings, read once from environment variables. Paths start at the repo root, never the current folder."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# The one place the metric version lives. A test checks it equals docs/metric-definitions.md.
METRIC_VERSION = "1.1.0"

SOURCE = os.environ.get("COMMERCEPULSE_SOURCE", "synthetic")
if SOURCE not in ("synthetic", "ga4"):
    raise ValueError(f"COMMERCEPULSE_SOURCE must be 'synthetic' or 'ga4', got {SOURCE!r}")

WAREHOUSE_PATH = Path(
    os.environ.get("COMMERCEPULSE_WAREHOUSE_PATH") or REPO_ROOT / "data" / "warehouse" / f"{SOURCE}.duckdb"
)
# shortcut: with COMMERCEPULSE_WAREHOUSE_PATH set, last_refresh still comes from this source's default manifest;
# add a COMMERCEPULSE_MANIFEST_PATH setting if warehouses are ever served from elsewhere.
MANIFEST_PATH = REPO_ROOT / "data" / "raw" / SOURCE / "manifest.json"

# Only the Vite dev server may call the API from a browser.
CORS_ORIGINS = ["http://localhost:5173"]
