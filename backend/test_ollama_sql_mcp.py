"""CLI entry point (delegates to inbound CLI adapter)."""

import os
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent
os.chdir(_BACKEND_DIR)
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.adapters.inbound.cli.main import main

if __name__ == "__main__":
    main()
