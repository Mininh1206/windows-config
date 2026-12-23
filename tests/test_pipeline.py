"""Unit tests for the installation pipeline, diagnostics, and main CLI entrypoints."""

import io
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.core.console import ConsoleWriter
from src.core.diagnostics import get_system_diagnostics
from src.core.pipeline import run_installation_pipeline
from src.main import build_cli_overrides


class TestPipelineResilience(unittest.TestCase):
    """Verify pipeline fault isolation, parent-extra deferral, and diagnostics."""

    @patch("src.core.pipeline.apply_direct_configuration", return_value=True)
    @patch("src.core.pipeline.install_app")
    def test_pipeline_continues_when_one_app_raises(self, mock_install, _mock_cfg):
        """An unhandled exception in one app must be isolated so remaining apps run."""
        mock_install.side_effect = [
            (True, False),
            RuntimeError("Simulated crash in app2"),
            (True, True),
        ]
        mock_apps = [
            {"folder_path": "apps/utilidades/app1", "manifest": {"id": "app1", "name": "App 1", "config": {"has_direct_config": False}}},
            {"folder_path": "apps/utilidades/app2", "manifest": {"id": "app2", "name": "App 2", "config": {"has_direct_config": True}}},
            {"folder_path": "apps/utilidades/app3", "manifest": {"id": "app3", "name": "App 3", "config": {"has_direct_config": False}}},
        ]

        results = run_installation_pipeline(
            ordered_selected=mock_apps,
            installers_dir="dummy",
            target_drive="C:",
            target_paths={},
            dry_run=False,
            log=MagicMock(),
            console=ConsoleWriter(stream=io.StringIO()),
        )

        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]["Status"], "SUCCESS")
        self.assertEqual(results[1]["Status"], "ERROR")
        self.assertEqual(results[2]["Status"], "INSTALLED")

    @patch("src.core.pipeline.apply_direct_configuration", return_value=True)
    @patch("src.core.pipeline.install_app", return_value=(True, False))
    def test_pipeline_defers_parent_config_until_extras_complete(self, _mock_install, mock_cfg):
        """Parent app configuration must execute only after its selected extras finish."""
        ordered = [
            {"folder_path": "apps/utilidades/parent", "manifest": {"id": "parent", "name": "Parent", "config": {"has_direct_config": True}}},
            {"folder_path": "apps/utilidades/parent/extras/ext1", "parent_app_id": "parent", "manifest": {"id": "ext1", "name": "Extra 1", "config": {"has_direct_config": True}}},
        ]

        results = run_installation_pipeline(
            ordered_selected=ordered,
            installers_dir="dummy",
            target_drive="C:",
            target_paths={},
            dry_run=False,
            log=MagicMock(),
            console=ConsoleWriter(stream=io.StringIO()),
        )

        self.assertEqual(len(results), 2)
        # First config call is the extra; second call is the deferred parent
        called_folders = [call[0][0] for call in mock_cfg.call_args_list]
        self.assertEqual(
            called_folders,
            ["apps/utilidades/parent/extras/ext1", "apps/utilidades/parent"],
        )

    def test_diagnostics_and_cli_overrides(self):
        """Host diagnostics must populate standard keys; CLI overrides must merge cleanly."""
        info = get_system_diagnostics({"apps": "C:"})
        self.assertIn("TotalRAM_GB", info)
        self.assertIn("FreeRAM_GB", info)
        self.assertEqual(info["TargetDrive"], "C:")

        ns = SimpleNamespace(
            target_drive="D:",
            drive_apps="A:",
            drive_games="J:",
            drive_data=None,
            drive=["vms=E:"],
        )
        overrides = build_cli_overrides(ns)
        self.assertEqual(overrides, {"apps": "A:", "games": "J:", "data": "D:", "vms": "E:"})


if __name__ == "__main__":
    unittest.main()
