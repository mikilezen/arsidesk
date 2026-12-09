"""JSON Lines process adapter: ``python -m office_cua.plugin_stdio``."""

from __future__ import annotations

import sys
from typing import TextIO

from .plugin import ComputerUsePlugin, create_default_plugin


def serve_stdio(
    plugin: ComputerUsePlugin | None = None,
    *,
    input_stream: TextIO | None = None,
    output_stream: TextIO | None = None,
) -> None:
    """Read one JSON request per line and write exactly one JSON response per line."""
    source = input_stream or sys.stdin
    sink = output_stream or sys.stdout
    active_plugin = plugin or create_default_plugin()
    for line in source:
        if not line.strip():
            continue
        sink.write(active_plugin.handle_json(line))
        sink.write("\n")
        sink.flush()


def main() -> None:
    serve_stdio()


if __name__ == "__main__":
    main()
