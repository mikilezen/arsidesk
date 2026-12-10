"""FastAPI entrypoint for running the ArsiDesk agent service."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional when env vars are already set
    load_dotenv = None

import uvicorn

from arsidesk.server import create_app


def _load_env() -> None:
    if load_dotenv is None:
        return
    load_dotenv()
    local_env = Path(__file__).resolve().parent / ".env"
    if local_env.exists():
        load_dotenv(local_env)


_load_env()
app = create_app()


def main() -> None:
    """Start the ArsiDesk FastAPI server from environment configuration."""
    host = os.getenv("ARSIDESK_AGENT_HOST", "127.0.0.1")
    port = int(os.getenv("ARSIDESK_AGENT_PORT", "8765"))
    log_level = os.getenv("ARSIDESK_LOG_LEVEL", "info")
    uvicorn.run(app, host=host, port=port, log_level=log_level)


if __name__ == "__main__":
    main()
