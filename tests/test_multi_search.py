"""Unit tests for the multi-repository package search module."""

import subprocess
import unittest
from unittest.mock import MagicMock, patch

from src.core.multi_search import (
    search_all_repositories,
    search_choco,
    search_scoop,
    search_winget,
)


class TestMultiSearch(unittest.TestCase):
    """Verify Winget, Chocolatey, Scoop, and aggregated search behavior."""

    @patch("src.core.multi_search._winget_query")
    def test_search_winget_normalizes_source(self, mock_winget):
        """Winget results should be normalized with source='winget'."""
        # Arrange
        mock_winget.return_value = [
            {"name": "Git", "id": "Git.Git", "version": "2.47.0", "source": "msstore"}
        ]

        # Act
        results = search_winget("git", log=MagicMock())

        # Assert
        self.assertEqual(
            results,
            [{"source": "winget", "name": "Git", "id": "Git.Git", "version": "2.47.0"}],
        )

    @patch("src.core.multi_search.subprocess.run")
    @patch("src.core.multi_search.shutil.which", return_value="choco.exe")
    def test_search_choco_falls_back_to_broad_search(self, _mock_which, mock_run):
        """When exact Chocolatey lookup yields 0 packages, broad search must run."""
        # Arrange
        mock_run.side_effect = [
            MagicMock(stdout="Chocolatey v2.0\n0 packages found.\n"),
            MagicMock(stdout="Chocolatey v2.0\ngit 2.47.0\ngit.install 2.47.0\n2 packages found.\n"),
        ]

        # Act
        results = search_choco("git", log=MagicMock())

        # Assert
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["source"], "choco")
        self.assertEqual(results[0]["id"], "git")

    @patch("src.core.multi_search.subprocess.run")
    @patch("src.core.multi_search.shutil.which", return_value="scoop.exe")
    def test_search_scoop_parses_table_and_handles_timeout(self, _mock_which, mock_run):
        """Scoop table rows after dashes must parse cleanly; timeouts return []."""
        # Arrange
        mock_run.return_value = MagicMock(
            stdout="Name    Version   Source\n----    -------   ------\nripgrep  14.1.0   main\n"
        )

        # Act
        results = search_scoop("ripgrep", log=MagicMock())

        # Assert
        self.assertEqual(
            results,
            [{"source": "scoop", "name": "ripgrep", "id": "ripgrep", "version": "14.1.0"}],
        )

        # Arrange timeout
        mock_logger = MagicMock()
        mock_run.side_effect = subprocess.TimeoutExpired(cmd=["scoop"], timeout=8)
        self.assertEqual(search_scoop("slow", log=mock_logger), [])
        mock_logger.warning.assert_called_once()

    @patch("src.core.multi_search.search_scoop", return_value=[{"source": "scoop", "id": "s"}])
    @patch("src.core.multi_search.search_choco", return_value=[{"source": "choco", "id": "c"}])
    @patch("src.core.multi_search.search_winget", return_value=[{"source": "winget", "id": "w"}])
    def test_search_all_repositories_preserves_priority_order(self, _w, _c, _s):
        """Aggregated results must preserve Winget -> Choco -> Scoop ordering."""
        # Act
        merged = search_all_repositories("tool", log=MagicMock())

        # Assert
        self.assertEqual([item["source"] for item in merged], ["winget", "choco", "scoop"])


if __name__ == "__main__":
    unittest.main()
