"""Sandboxed unit tests for reverse dotfile synchronization (sync_dotfiles.py)."""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock

from src.core.sync_dotfiles import perform_sync, scan_syncable_dotfiles


class TestSyncDotfiles(unittest.TestCase):
    """Verify manifest scanning, diff detection, dry-run, and reverse sync."""

    def test_scan_and_perform_sync_sandboxed(self):
        """Modified live files must be detected and copied back into repo files/."""
        # Arrange
        with tempfile.TemporaryDirectory() as sandbox_dir:
            apps_dir = os.path.join(sandbox_dir, "apps")
            app_folder = os.path.join(apps_dir, "ux_ui", "test_app")
            files_dir = os.path.join(app_folder, "files")
            os.makedirs(files_dir, exist_ok=True)

            system_dir = os.path.join(sandbox_dir, "SystemUserProfile")
            os.makedirs(system_dir, exist_ok=True)
            sys_file = os.path.join(system_dir, ".testconfig")
            with open(sys_file, "w", encoding="utf-8") as handle:
                handle.write("theme=dark\nfontSize=16\n")

            repo_file = os.path.join(files_dir, "config.txt")
            with open(repo_file, "w", encoding="utf-8") as handle:
                handle.write("theme=light\nfontSize=12\n")

            manifest = {
                "id": "test_app",
                "name": "Test App",
                "category": "ux_ui",
                "config": {
                    "has_direct_config": True,
                    "files": [
                        {
                            "source": "config.txt",
                            "destination": sys_file,
                            "create_backup": True,
                        }
                    ],
                },
            }
            with open(os.path.join(app_folder, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest, handle, indent=2)

            # Act: scan and sync
            items = scan_syncable_dotfiles(apps_dir, log=MagicMock())
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0]["system_exists"])
            self.assertTrue(items[0]["repo_exists"])
            self.assertTrue(items[0]["is_modified"])

            results = perform_sync(items, dry_run=False, log=MagicMock())

            # Assert
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0]["success"])
            self.assertEqual(results[0]["status"], "SYNCED")
            with open(repo_file, "r", encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "theme=dark\nfontSize=16\n")

    def test_perform_sync_dry_run_and_missing_file(self):
        """Dry-run must not write files, and missing source files must fail cleanly."""
        # Arrange
        with tempfile.TemporaryDirectory() as sandbox_dir:
            sys_file = os.path.join(sandbox_dir, "live.cfg")
            repo_file = os.path.join(sandbox_dir, "repo.cfg")
            with open(sys_file, "w", encoding="utf-8") as handle:
                handle.write("live_data")

            items = [
                {
                    "app_name": "DryApp",
                    "source_name": "repo.cfg",
                    "system_file_path": sys_file,
                    "repo_file_path": repo_file,
                },
                {
                    "app_name": "MissingApp",
                    "source_name": "missing.cfg",
                    "system_file_path": os.path.join(sandbox_dir, "nope.cfg"),
                    "repo_file_path": os.path.join(sandbox_dir, "repo_missing.cfg"),
                },
            ]

            # Act
            results = perform_sync(items, dry_run=True, log=MagicMock())

            # Assert
            self.assertEqual(results[0]["status"], "SIMULATED")
            self.assertTrue(results[0]["success"])
            self.assertFalse(os.path.exists(repo_file))
            self.assertFalse(results[1]["success"])


if __name__ == "__main__":
    unittest.main()
