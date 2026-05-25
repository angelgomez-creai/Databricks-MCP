"""Start the API from the repository root: python run.py"""

import os
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent / "backend"
os.chdir(_BACKEND)
sys.path.insert(0, str(_BACKEND))

if __name__ == "__main__":
    import uvicorn

    from app.config.settings import settings

    uvicorn.run(
        "app.adapters.inbound.http.api:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
        reload_dirs=[str(_BACKEND)],
    )
