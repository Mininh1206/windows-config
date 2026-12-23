"""Unit tests for the Keep-Awake power management module."""

import unittest
from unittest.mock import MagicMock, patch

from src.core.power import (
    ES_CONTINUOUS,
    ES_DISPLAY_REQUIRED,
    ES_SYSTEM_REQUIRED,
    keep_awake,
)


class TestPowerManagement(unittest.TestCase):
    """Verify Windows execution-state toggling, exception safety, and cross-OS no-op."""

    @patch("sys.platform", "win32")
    @patch("ctypes.windll.kernel32.SetThreadExecutionState")
    def test_keep_awake_calls_windows_api(self, mock_set_state):
        """On Windows, keep_awake must enable flags on entry and restore on exit."""
        # Arrange
        mock_set_state.return_value = 0x80000003
        mock_logger = MagicMock()

        # Act
        with keep_awake(log=mock_logger):
            mock_set_state.assert_called_with(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            )

        # Assert: restored to ES_CONTINUOUS after exiting context manager
        self.assertEqual(mock_set_state.call_count, 2)
        mock_set_state.assert_called_with(ES_CONTINUOUS)

    @patch("sys.platform", "win32")
    @patch("ctypes.windll.kernel32.SetThreadExecutionState")
    def test_keep_awake_restores_on_exception(self, mock_set_state):
        """Power state must still be restored when the wrapped block raises."""
        # Arrange
        mock_set_state.return_value = 0x80000003
        mock_logger = MagicMock()

        # Act
        with self.assertRaises(ValueError):
            with keep_awake(log=mock_logger):
                raise ValueError("Simulated failure during installation")

        # Assert: restoration was executed in finally
        self.assertEqual(mock_set_state.call_count, 2)
        mock_set_state.assert_called_with(ES_CONTINUOUS)

    @patch("sys.platform", "win32")
    @patch("ctypes.windll.kernel32.SetThreadExecutionState")
    def test_keep_awake_handles_api_errors_gracefully(self, mock_set_state):
        """Unexpected ctypes errors must be logged without aborting the caller."""
        # Arrange
        mock_set_state.side_effect = OSError("API unavailable")
        mock_logger = MagicMock()

        # Act
        with keep_awake(log=mock_logger):
            executed = True

        # Assert
        self.assertTrue(executed)
        self.assertGreaterEqual(mock_logger.debug.call_count, 2)

    @patch("sys.platform", "linux")
    def test_keep_awake_non_windows_safe(self):
        """On non-Windows platforms, keep_awake must act as a safe no-op."""
        # Arrange & Act
        with keep_awake(log=MagicMock()):
            ran = True

        # Assert
        self.assertTrue(ran)


if __name__ == "__main__":
    unittest.main()
