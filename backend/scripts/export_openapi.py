"""Write the API's OpenAPI description to a file, without starting a server or needing a warehouse.

Usage:  uv run python backend/scripts/export_openapi.py frontend/openapi.json
`uv run poe gen-api` runs this and then regenerates frontend/src/api/schema.d.ts from the file.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `import app` finds backend/app

from app.main import app  # noqa: E402 (needs the path above)

Path(sys.argv[1]).write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
