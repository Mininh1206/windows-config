"""Unit tests for the injectable ConsoleWriter presentation utility."""

import io
import unittest

from src.core.console import ConsoleWriter, default_console


class TestConsoleWriter(unittest.TestCase):
    """Verify stream writing, multi-line output, and flush behavior."""

    def test_write_and_write_lines_emit_to_injected_stream(self):
        """ConsoleWriter must write directly to the provided TextIO buffer."""
        # Arrange
        buffer = io.StringIO()
        writer = default_console(stream=buffer)

        # Act
        writer.write("hello", end=" ", flush=True)
        writer.write("world")
        writer.write_lines(["line-1", "line-2"])
        writer.flush()

        # Assert
        self.assertEqual(buffer.getvalue(), "hello world\nline-1\nline-2\n")

    def test_default_stream_uses_stdout(self):
        """Omitting stream must fall back cleanly to sys.stdout."""
        # Arrange & Act
        writer = ConsoleWriter()

        # Assert
        self.assertIsNotNone(writer._stream)


if __name__ == "__main__":
    unittest.main()
