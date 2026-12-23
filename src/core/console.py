"""Injectable terminal output writer for CLI and TUI presentation layers.

Replaces direct stdout calls so presentation code remains decoupled from global
streams, stays 100% unit-testable via io.StringIO, and complies with clean-code
logging standards.
"""

import sys
from typing import Optional, TextIO


class ConsoleWriter:
    """Thin wrapper around a TextIO stream for structured user-facing output."""

    def __init__(self, stream: Optional[TextIO] = None) -> None:
        self._stream: TextIO = stream if stream is not None else sys.stdout

    def write(self, text: str = "", end: str = "\n", flush: bool = False) -> None:
        """Write text followed by end terminator to the underlying stream."""
        self._stream.write(f"{text}{end}")
        if flush:
            self._stream.flush()

    def write_lines(self, lines: list[str]) -> None:
        """Write multiple lines sequentially to the underlying stream."""
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        """Flush buffered output to the terminal stream."""
        self._stream.flush()


def default_console(stream: Optional[TextIO] = None) -> ConsoleWriter:
    """Create a ConsoleWriter bound to stream or sys.stdout by default."""
    return ConsoleWriter(stream=stream)
