"""Run the FastAPI server from the backend directory."""

import os
import sys
from pathlib import Path

import uvicorn

_BACKEND_DIR = Path(__file__).resolve().parent
os.chdir(_BACKEND_DIR)
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.config.settings import settings  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(
        "app.adapters.inbound.http.api:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
        reload_dirs=[str(_BACKEND_DIR)],
    )
