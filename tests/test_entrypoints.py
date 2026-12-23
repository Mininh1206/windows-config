"""Unit tests for top-level CLI entrypoints (main.py, builder.py, build_exe.py)."""

import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.build_exe import build_standalone_exe
from src.builder import main as builder_main
from src.core.console import ConsoleWriter
from src.main import main as configurator_main


class TestCLIEntrypoints(unittest.TestCase):
    """Verify CLI flag parsing, dispatch, and standalone build orchestration."""

    @patch("src.main.run_installation_pipeline", return_value=[{"Application": "Git", "Installed": "Simulated", "Configured": "N/A", "Status": "SIMULATED"}])
    @patch("src.main.export_location_env_vars")
    @patch("src.main.prompt_all_locations", return_value={"apps": "C:", "games": "C:", "data": "C:"})
    def test_main_single_app_dry_run_executes_pipeline(self, _mock_prompt, _mock_export, mock_pipe):
        """Running main with --dry-run --app git must invoke the pipeline cleanly."""
        buf = io.StringIO()
        configurator_main(
            argv=["--dry-run", "--app", "git"],
            log=MagicMock(),
            console=ConsoleWriter(stream=buf),
        )
        mock_pipe.assert_called_once()
        self.assertIn("FINAL EXECUTION SUMMARY", buf.getvalue())

    @patch("src.builder.interactive_sync_dotfiles")
    def test_builder_cli_sync_flag_dispatches_directly(self, mock_sync):
        """Passing --sync-from-system must jump straight to reverse dotfile sync."""
        writer = ConsoleWriter(stream=io.StringIO())
        builder_main(argv=["--sync-from-system"], console=writer)
        mock_sync.assert_called_once_with(console=writer)

    @patch("src.builder.interactive_create_extra")
    @patch("src.builder.tui_select_menu", return_value={"value": "extra"})
    def test_builder_cli_menu_dispatches_selected_action(self, _mock_menu, mock_extra):
        """Selecting 'extra' in the Builder menu must invoke interactive_create_extra."""
        writer = ConsoleWriter(stream=io.StringIO())
        builder_main(argv=[], console=writer)
        mock_extra.assert_called_once_with(console=writer)

    @patch("src.build_exe.subprocess.run")
    @patch("src.build_exe.os.path.exists", return_value=True)
    @patch("src.build_exe.os.path.getsize", return_value=10 * 1024 * 1024)
    def test_build_standalone_exe_success_and_failure(self, _mock_size, _mock_exists, mock_run):
        """build_standalone_exe returns True when PyInstaller succeeds and exe exists."""
        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)
        mock_run.return_value = MagicMock(returncode=0)
        with patch.dict("sys.modules", {"PyInstaller": MagicMock()}):
            self.assertTrue(build_standalone_exe(console=writer, log=MagicMock()))
            self.assertIn("BUILD SUCCESS", buf.getvalue())

            mock_run.return_value = MagicMock(returncode=1)
            self.assertFalse(build_standalone_exe(console=writer, log=MagicMock()))


if __name__ == "__main__":
    unittest.main()
