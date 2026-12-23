"""Unit tests for the Winget search wrapper in src/core/winget_search.py."""

import subprocess
import unittest
from unittest.mock import MagicMock, patch

from src.core.winget_search import search_winget


class TestWingetSearch(unittest.TestCase):
    """Verify Winget output parsing, missing binary handling, and error resilience."""

    @patch("src.core.winget_search.shutil.which", return_value=None)
    def test_search_winget_returns_empty_when_winget_missing(self, _mock_which):
        """Missing winget binary must return an empty list without spawning subprocess."""
        # Arrange & Act
        results = search_winget("git", log=MagicMock())

        # Assert
        self.assertEqual(results, [])

    def test_search_winget_returns_empty_for_blank_query(self):
        """Blank queries must short-circuit immediately."""
        # Arrange & Act
        results = search_winget("   ", log=MagicMock())

        # Assert
        self.assertEqual(results, [])

    @patch("src.core.winget_search.subprocess.run")
    @patch("src.core.winget_search.shutil.which", return_value=r"C:\Windows\winget.exe")
    def test_search_winget_parses_tabular_output(self, _mock_which, mock_run):
        """Standard Winget tabular output should be parsed into structured dicts."""
        # Arrange
        sample_stdout = (
            "Name                Id                  Version   Source\n"
            "--------------------------------------------------------\n"
            "Git                 Git.Git             2.47.0    winget\n"
            "GitHub Desktop      GitHub.GitHubDesktop\n"
        )
        mock_run.return_value = MagicMock(returncode=0, stdout=sample_stdout)

        # Act
        results = search_winget("git", log=MagicMock())

        # Assert
        self.assertEqual(len(results), 2)
        self.assertEqual(
            results[0],
            {"name": "Git", "id": "Git.Git", "version": "2.47.0", "source": "winget"},
        )
        self.assertEqual(
            results[1],
            {
                "name": "GitHub Desktop",
                "id": "GitHub.GitHubDesktop",
                "version": "Unknown",
                "source": "winget",
            },
        )

    @patch("src.core.winget_search.subprocess.run")
    @patch("src.core.winget_search.shutil.which", return_value=r"C:\Windows\winget.exe")
    def test_search_winget_handles_nonzero_exit_and_timeout(self, _mock_which, mock_run):
        """Non-zero exit codes and timeouts must return an empty list safely."""
        # Arrange: non-zero exit code
        mock_logger = MagicMock()
        mock_run.return_value = MagicMock(returncode=1, stdout="")

        # Act & Assert
        self.assertEqual(search_winget("nonexistent", log=mock_logger), [])

        # Arrange: timeout exception
        mock_run.side_effect = subprocess.TimeoutExpired(cmd=["winget"], timeout=15)

        # Act & Assert
        self.assertEqual(search_winget("slow", log=mock_logger), [])
        mock_logger.warning.assert_called_once()


if __name__ == "__main__":
    unittest.main()
