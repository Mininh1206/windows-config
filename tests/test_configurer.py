"""Sandboxed unit tests for configurer.py and process_manager.py."""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.core.configurer import (
    apply_direct_configuration,
    resolve_path_vars,
    restart_processes,
    stop_processes,
)
from src.core.process_manager import is_process_running, launch_detached_process


class TestConfigurer(unittest.TestCase):
    """Verify dotfile deployment, backups, path-traversal guards, hooks, and processes."""

    def test_resolve_path_vars(self):
        """Environment tokens and drive aliases must resolve cleanly."""
        orig_env = dict(os.environ)
        try:
            user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
            res = resolve_path_vars("$HOME/AppData/Roaming/Test")
            self.assertTrue(res.startswith(user_profile))
            self.assertNotIn("$HOME", res)

            res_appdata = resolve_path_vars("$env:APPDATA/TestConfig")
            self.assertNotIn("$env:APPDATA", res_appdata)

            os.environ["DRIVE_APPS"] = "A:"
            os.environ["DRIVE_GAMES"] = "J:"
            os.environ["DRIVE_DATA"] = "D:"
            self.assertTrue(resolve_path_vars("$DRIVE_APPS/Apps").startswith("A:"))
            self.assertTrue(resolve_path_vars("$DRIVE_GAMES/SteamLibrary").startswith("J:"))
            self.assertTrue(resolve_path_vars("$DRIVE_DATA/Data").startswith("D:"))
        finally:
            os.environ.clear()
            os.environ.update(orig_env)

    def test_apply_direct_configuration_files_and_backup(self):
        """Deploying over an existing file must write a timestamped .bak copy."""
        with tempfile.TemporaryDirectory() as temp_dir:
            app_dir = os.path.join(temp_dir, "test_app")
            files_dir = os.path.join(app_dir, "files")
            os.makedirs(files_dir, exist_ok=True)

            with open(os.path.join(files_dir, "settings.json"), "w", encoding="utf-8") as handle:
                handle.write('{"theme": "dark", "version": 2}')

            dest_dir = os.path.join(temp_dir, "AppData", "Roaming", "TestApp")
            os.makedirs(dest_dir, exist_ok=True)
            dest_file = os.path.join(dest_dir, "settings.json")
            with open(dest_file, "w", encoding="utf-8") as handle:
                handle.write('{"theme": "light", "version": 1}')

            manifest = {
                "id": "test_app",
                "name": "Test App",
                "config": {
                    "has_direct_config": True,
                    "files": [
                        {
                            "source": "settings.json",
                            "destination": dest_file,
                            "create_backup": True,
                        }
                    ],
                    "commands": [],
                    "environment_vars": {},
                },
            }
            with open(os.path.join(app_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)

            success = apply_direct_configuration(app_dir, target_paths={}, dry_run=False, log=MagicMock())
            self.assertTrue(success)

            with open(dest_file, "r", encoding="utf-8") as handle:
                self.assertEqual(handle.read(), '{"theme": "dark", "version": 2}')

            bak_files = [f for f in os.listdir(dest_dir) if "settings.json.bak_" in f]
            self.assertEqual(len(bak_files), 1)

    def test_apply_direct_configuration_blocks_path_traversal(self):
        """Manifest file rules attempting '..' traversal must be rejected safely."""
        with tempfile.TemporaryDirectory() as temp_dir:
            app_dir = os.path.join(temp_dir, "evil_app")
            os.makedirs(os.path.join(app_dir, "files"), exist_ok=True)
            manifest = {
                "id": "evil_app",
                "name": "Evil App",
                "config": {
                    "has_direct_config": True,
                    "files": [
                        {
                            "source": os.path.join("..", "secret.txt"),
                            "destination": os.path.join(temp_dir, "out.txt"),
                        }
                    ],
                },
            }
            with open(os.path.join(app_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)

            success = apply_direct_configuration(app_dir, target_paths={}, dry_run=False, log=MagicMock())
            self.assertFalse(success)

    def test_apply_direct_configuration_environment_vars_and_dry_run(self):
        """Declared env vars must be exported, and dry-run must skip side effects."""
        orig_env = dict(os.environ)
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                app_dir = os.path.join(temp_dir, "env_app")
                os.makedirs(app_dir, exist_ok=True)
                manifest = {
                    "id": "env_app",
                    "name": "Env App",
                    "config": {
                        "has_direct_config": True,
                        "files": [],
                        "commands": [],
                        "environment_vars": {"TEST_CUSTOM_CONFIG_VAR": "custom_value_456"},
                    },
                }
                with open(os.path.join(app_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                    json.dump(manifest, handle)

                self.assertTrue(apply_direct_configuration(app_dir, {}, dry_run=True, log=MagicMock()))
                self.assertNotIn("TEST_CUSTOM_CONFIG_VAR", os.environ)

                self.assertTrue(apply_direct_configuration(app_dir, {}, dry_run=False, log=MagicMock()))
                self.assertEqual(os.environ.get("TEST_CUSTOM_CONFIG_VAR"), "custom_value_456")
        finally:
            os.environ.clear()
            os.environ.update(orig_env)

    @patch("src.core.configurer.subprocess.run")
    def test_apply_direct_configuration_ps1_hook_uses_env_var(self, mock_subproc):
        """configure.ps1 must be passed via _WC_SCRIPT_PATH env var with no path interpolation."""
        mock_subproc.return_value = MagicMock(returncode=0, stdout="Hook executed", stderr="")
        with tempfile.TemporaryDirectory() as temp_dir:
            app_dir = os.path.join(temp_dir, "hook_app")
            os.makedirs(app_dir, exist_ok=True)
            ps1_file = os.path.join(app_dir, "configure.ps1")
            with open(ps1_file, "w", encoding="utf-8") as handle:
                handle.write("# dummy hook")

            manifest = {
                "id": "hook_app",
                "name": "Hook App",
                "config": {"has_direct_config": True, "files": [], "commands": [], "environment_vars": {}},
            }
            with open(os.path.join(app_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)

            success = apply_direct_configuration(app_dir, target_paths={}, dry_run=False, log=MagicMock())
            self.assertTrue(success)
            mock_subproc.assert_called_once()
            call_cmd = mock_subproc.call_args[0][0]
            call_kwargs = mock_subproc.call_args[1]
            self.assertIn(call_cmd[0], ["powershell", "pwsh"])
            self.assertEqual(call_kwargs["cwd"], app_dir)
            self.assertEqual(call_kwargs["env"]["_WC_SCRIPT_PATH"], ps1_file)

    @patch("src.core.process_manager.launch_detached_process")
    @patch("src.core.process_manager.is_process_running")
    @patch("src.core.process_manager.subprocess.run")
    def test_process_lifecycle_stop_and_restart(self, mock_subproc, mock_is_running, mock_launch):
        """stop_processes and restart_processes must coordinate active processes cleanly."""
        mock_is_running.side_effect = lambda name, log=None: name.lower() in ["powertoys", "everything"]
        mock_subproc.return_value = MagicMock(returncode=0, stdout="", stderr="")

        active = stop_processes(["PowerToys", "NonExistentApp", "Everything.exe"], log=MagicMock())
        self.assertEqual(active, ["PowerToys", "Everything"])

        restart_processes(["PowerToys", "Everything"], active_processes=["PowerToys"], log=MagicMock())
        self.assertTrue(mock_launch.called or mock_subproc.called)

    @patch("src.core.process_manager.subprocess.run")
    def test_is_process_running_and_launch_detached_escape_quotes(self, mock_subproc):
        """Process names and paths with single quotes must be escaped before PowerShell."""
        mock_subproc.return_value = MagicMock(returncode=0)
        self.assertTrue(is_process_running("O'Brien.exe"))
        cmd_str = " ".join(mock_subproc.call_args[0][0])
        self.assertIn("O''Brien", cmd_str)

        self.assertTrue(launch_detached_process(r"C:\NonExistent\O'App\app.exe", log=MagicMock()))
        launch_cmd = " ".join(mock_subproc.call_args[0][0])
        self.assertIn("O''App", launch_cmd)

    def test_apply_direct_configuration_nonexistent_manifest(self):
        """Folders without manifest.json must return False cleanly."""
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertFalse(apply_direct_configuration(temp_dir, {}, dry_run=False, log=MagicMock()))


if __name__ == "__main__":
    unittest.main()
