"""Unit tests for the catalog_validator module (schema, extras, online check, report)."""

import io
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.core.catalog_validator import (
    check_winget_id_online,
    print_validation_report,
    validate_app_manifest,
    validate_catalog,
)
from src.core.console import ConsoleWriter


class TestCatalogValidator(unittest.TestCase):
    """Verify manifest validation rules, nested extra guards, and report rendering."""

    def test_validate_app_manifest_missing_and_invalid_json(self):
        """Missing manifest.json and malformed JSON must return valid=False."""
        # Arrange & Act: empty directory
        with tempfile.TemporaryDirectory() as tmp:
            res_missing = validate_app_manifest(tmp)
            self.assertFalse(res_missing["valid"])

            # Malformed JSON
            with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as handle:
                handle.write("{bad json")
            res_bad = validate_app_manifest(tmp)
            self.assertFalse(res_bad["valid"])

    def test_validate_app_manifest_detects_schema_and_nesting_errors(self):
        """Invalid fields, nested extras, $PSScriptRoot, and missing files must fail."""
        # Arrange
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "extras"), exist_ok=True)
            manifest = {
                "id": "",
                "name": "",
                "category": "invalid_cat",
                "priority": 99,
                "install": {"type": "choco"},
                "config": {
                    "has_direct_config": True,
                    "commands": ["& $PSScriptRoot\\configure.ps1"],
                    "files": [{"source": "missing.cfg"}],
                },
            }
            with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)

            # Act
            res = validate_app_manifest(tmp, is_extra=True)

            # Assert
            self.assertFalse(res["valid"])
            self.assertGreaterEqual(len(res["errors"]), 6)

    @patch("src.core.catalog_validator.search_winget")
    @patch("src.core.catalog_validator.check_winget_id_online", return_value=False)
    def test_validate_winget_online_and_binary_warning(self, _mock_online, mock_search):
        """Failed online lookup must suggest IDs; missing local installer must warn."""
        # Arrange
        mock_search.return_value = [{"id": "Git.Git", "name": "Git", "version": "2.47"}]
        with tempfile.TemporaryDirectory() as tmp:
            # Winget online failure
            winget_dir = os.path.join(tmp, "wapp")
            os.makedirs(winget_dir)
            with open(os.path.join(winget_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "id": "wapp",
                        "name": "Git",
                        "category": "herramientas",
                        "priority": 1,
                        "install": {"type": "winget", "package_id": "Wrong.Id"},
                        "config": {"has_direct_config": False},
                    },
                    handle,
                )
            res_w = validate_app_manifest(winget_dir, check_online=True)
            self.assertFalse(res_w["valid"])
            self.assertTrue(len(res_w["suggestions"]) == 1)

            # Local installer warning
            exe_dir = os.path.join(tmp, "eapp")
            os.makedirs(exe_dir)
            with open(os.path.join(exe_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "id": "eapp",
                        "name": "ExeApp",
                        "category": "utilidades",
                        "priority": 2,
                        "install": {"type": "exe", "package_id": "setup.exe"},
                        "config": {"has_direct_config": False},
                    },
                    handle,
                )
            res_e = validate_app_manifest(exe_dir, installers_dir=tmp)
            self.assertTrue(res_e["valid"])
            self.assertEqual(len(res_e["warnings"]), 1)

    @patch("src.core.catalog_validator.subprocess.run")
    @patch("src.core.catalog_validator.shutil.which", return_value="winget.exe")
    def test_check_winget_id_online_and_report_rendering(self, _mock_which, mock_run):
        """Online Winget check and validation report table must execute cleanly."""
        # Arrange
        mock_run.return_value = MagicMock(returncode=0)
        self.assertTrue(check_winget_id_online("Git.Git"))

        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)
        sample_results = [
            {
                "app_id": "ok_app",
                "name": "OK App",
                "is_extra": False,
                "valid": True,
                "errors": [],
                "warnings": [],
                "suggestions": [],
            },
            {
                "app_id": "bad_extra",
                "name": "Bad Extra",
                "is_extra": True,
                "valid": False,
                "errors": ["Missing id"],
                "warnings": [],
                "suggestions": ["Suggested Winget IDs: Foo.Bar"],
            },
        ]

        # Act
        print_validation_report(sample_results, console=writer)

        # Assert
        output = buf.getvalue()
        self.assertIn("OK App", output)
        self.assertIn("Bad Extra", output)
        self.assertIn("Error Details", output)

    def test_validate_catalog_walks_apps_and_extras(self):
        """validate_catalog must discover both parent apps and nested extras."""
        # Arrange
        with tempfile.TemporaryDirectory() as tmp:
            parent_dir = os.path.join(tmp, "utilidades", "parent_app")
            extra_dir = os.path.join(parent_dir, "extras", "child_extra")
            os.makedirs(extra_dir)
            for folder, app_id in [(parent_dir, "parent_app"), (extra_dir, "child_extra")]:
                with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as handle:
                    json.dump(
                        {
                            "id": app_id,
                            "name": app_id,
                            "category": "utilidades",
                            "priority": 2,
                            "install": {"type": "script"},
                            "config": {"has_direct_config": False},
                        },
                        handle,
                    )

            # Act
            results = validate_catalog(tmp, specific_apps=["parent_app"])

            # Assert
            self.assertEqual([r["app_id"] for r in results], ["parent_app", "child_extra"])


if __name__ == "__main__":
    unittest.main()
