"""Sandboxed end-to-end deployment tests across every application in apps/.

Verifies that every app declaring direct configuration deploys its files cleanly
into an isolated temporary directory without touching the host OS.
"""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APPS_DIR = os.path.join(PROJECT_ROOT, "apps")

from src.core.configurer import apply_direct_configuration, resolve_path_vars


class TestIsolatedAppDeploy(unittest.TestCase):
    """Verify sandboxed dry-run and live dotfile deployment for all catalog apps."""

    def get_all_app_folders(self):
        """Return all valid application directories containing manifest.json."""
        folders = []
        valid_cats = {
            "ux_ui", "ides", "frameworks", "herramientas",
            "vms", "agil", "navegadores", "utilidades", "juegos",
        }
        for cat in os.listdir(APPS_DIR):
            cat_dir = os.path.join(APPS_DIR, cat)
            if not os.path.isdir(cat_dir) or cat not in valid_cats:
                continue
            for app in os.listdir(cat_dir):
                app_dir = os.path.join(cat_dir, app)
                if os.path.isdir(app_dir) and os.path.exists(os.path.join(app_dir, "manifest.json")):
                    folders.append(app_dir)
        return folders

    def test_all_apps_sandboxed_deploy(self):
        """Every direct-config app must deploy its files safely inside a temp sandbox."""
        app_folders = self.get_all_app_folders()
        self.assertGreater(len(app_folders), 0, "At least one app must exist in apps/")

        for folder in app_folders:
            with open(os.path.join(folder, "manifest.json"), "r", encoding="utf-8") as handle:
                manifest = json.load(handle)

            app_id = manifest.get("id")
            if not manifest.get("config", {}).get("has_direct_config", False):
                continue

            with self.subTest(app=app_id):
                with tempfile.TemporaryDirectory() as temp_dir:
                    sandbox_paths = {
                        "DriveLetter": temp_dir[:2] if len(temp_dir) >= 2 else "C:",
                        "UserProfilePath": os.path.join(temp_dir, "User"),
                        "AppDataPath": os.path.join(temp_dir, "User", "AppData", "Roaming"),
                        "LocalAppDataPath": os.path.join(temp_dir, "User", "AppData", "Local"),
                        "DocumentsPath": os.path.join(temp_dir, "User", "Documents"),
                        "ProgramFilesPath": os.path.join(temp_dir, "ProgramFiles"),
                        "ProgramDataPath": os.path.join(temp_dir, "ProgramData"),
                    }

                    orig_env = dict(os.environ)
                    try:
                        os.environ["USERPROFILE"] = sandbox_paths["UserProfilePath"]
                        os.environ["HOME"] = sandbox_paths["UserProfilePath"]
                        os.environ["APPDATA"] = sandbox_paths["AppDataPath"]
                        os.environ["LOCALAPPDATA"] = sandbox_paths["LocalAppDataPath"]
                        os.environ["DOCUMENTS"] = sandbox_paths["DocumentsPath"]
                        os.environ["ProgramFiles"] = sandbox_paths["ProgramFilesPath"]
                        os.environ["ProgramFiles(x86)"] = sandbox_paths["ProgramFilesPath"]
                        os.environ["ProgramData"] = sandbox_paths["ProgramDataPath"]

                        # 1. Verify dry-run succeeds cleanly
                        self.assertTrue(
                            apply_direct_configuration(folder, sandbox_paths, dry_run=True, log=MagicMock()),
                            f"Dry-run failed for {app_id}",
                        )

                        # 2. Verify all declared source files exist and destinations resolve
                        files_list = manifest.get("config", {}).get("files", [])
                        for f_rule in files_list:
                            src_file = os.path.join(folder, "files", f_rule["source"])
                            self.assertTrue(os.path.exists(src_file), f"Missing source file '{src_file}'")
                            dest_resolved = resolve_path_vars(f_rule["destination"])
                            self.assertTrue(len(dest_resolved) > 0)
                            self.assertNotIn("$HOME", dest_resolved)
                            self.assertNotIn("$env:", dest_resolved)

                        # 3. Verify sandboxed deployment with subprocesses and process managers mocked
                        with patch("src.core.configurer.subprocess.run") as mock_subproc, \
                             patch("src.core.configurer.stop_processes", return_value=[]), \
                             patch("src.core.configurer.restart_processes"), \
                             patch("os.startfile", create=True):
                            mock_subproc.return_value = MagicMock(returncode=0, stdout="", stderr="")
                            self.assertTrue(
                                apply_direct_configuration(folder, sandbox_paths, dry_run=False, log=MagicMock()),
                                f"Sandboxed deploy failed for {app_id}",
                            )
                            for f_rule in files_list:
                                dest_resolved = resolve_path_vars(f_rule["destination"])
                                self.assertTrue(
                                    os.path.exists(dest_resolved),
                                    f"File '{dest_resolved}' was not deployed for {app_id}",
                                )
                    finally:
                        os.environ.clear()
                        os.environ.update(orig_env)


if __name__ == "__main__":
    unittest.main()
