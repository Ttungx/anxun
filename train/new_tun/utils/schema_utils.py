from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_output_schema(path: Path | str) -> dict[str, Any]:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)
