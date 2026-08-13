from __future__ import annotations

from pathlib import Path
import sys


# The Edge image explicitly copies the root-level tanwei_traffic package.
# Service-local pytest runs from services/edge-agent, so expose the repository
# root to reproduce that installed/container import boundary without changing
# production application imports.
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
