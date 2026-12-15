"""FastAPI entrypoint for running the ArsiDesk agent service."""

from __future__ import annotations

import os

import uvicorn

from arsidesk.server import create_app

app = create_app()


def main() -> None:
    """Start the ArsiDesk FastAPI server from Electron/process configuration."""
    host = os.getenv("ARSIDESK_AGENT_HOST", "127.0.0.1")
    port = int(os.getenv("ARSIDESK_AGENT_PORT", "8765"))
    log_level = os.getenv("ARSIDESK_LOG_LEVEL", "info")
    uvicorn.run(app, host=host, port=port, log_level=log_level)


if __name__ == "__main__":
    main()
