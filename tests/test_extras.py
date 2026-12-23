"""Unit tests for modular application extras (discovery, DAG, validation, scaffolding)."""

import json
import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.core.app_builder import create_app_package
from src.core.catalog_validator import validate_app_manifest
from src.core.dag import resolve_app_dependencies_and_order
from src.main import discover_applications, flatten_all_catalog_items


class TestExtrasArchitecture(unittest.TestCase):
    """Verify discovery, parent-before-extra ordering, nesting limits, and scaffolding."""

    def test_discover_applications_finds_extras(self):
        """discover_applications must attach extras under their parent application."""
        script_root = os.path.join(PROJECT_ROOT, "src")
        discovered = discover_applications(script_root)

        powertoys_app = next(
            (app for app in discovered if app["manifest"].get("id") == "powertoys"),
            None,
        )
        self.assertIsNotNone(powertoys_app, "PowerToys must exist in the catalog")
        self.assertIn("extras", powertoys_app)

        extra_ids = [extra["manifest"]["id"] for extra in powertoys_app["extras"]]
        self.assertIn("powertoys_everything", extra_ids)
        self.assertIn("powertoys_process_killer", extra_ids)

    def test_flatten_all_catalog_items(self):
        """Flattened catalog must include both parent applications and nested extras."""
        script_root = os.path.join(PROJECT_ROOT, "src")
        discovered = discover_applications(script_root)
        flat = flatten_all_catalog_items(discovered)

        flat_ids = [item["manifest"]["id"] for item in flat]
        self.assertIn("powertoys", flat_ids)
        self.assertIn("powertoys_everything", flat_ids)
        self.assertIn("powertoys_process_killer", flat_ids)

    def test_dag_resolves_parent_before_extra(self):
        """Selecting an extra must pull and order its parent app and dependencies first."""
        script_root = os.path.join(PROJECT_ROOT, "src")
        discovered = discover_applications(script_root)
        flat = flatten_all_catalog_items(discovered)

        extra_item = next(
            item for item in flat if item["manifest"]["id"] == "powertoys_everything"
        )
        ordered = resolve_app_dependencies_and_order([extra_item], flat)
        ordered_ids = [item["manifest"]["id"] for item in ordered]

        self.assertIn("powertoys", ordered_ids)
        self.assertIn("everything", ordered_ids)
        self.assertIn("powertoys_everything", ordered_ids)
        self.assertLess(
            ordered_ids.index("powertoys"),
            ordered_ids.index("powertoys_everything"),
        )

    def test_extra_cannot_contain_nested_extras(self):
        """Validator must reject any extra containing a nested extras/ directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            extra_folder = os.path.join(temp_dir, "testapp", "extras", "testextra")
            os.makedirs(os.path.join(extra_folder, "extras", "subextra"), exist_ok=True)

            manifest_content = {
                "id": "testextra",
                "name": "Test Extra",
                "category": "utilidades",
                "priority": 3,
                "parent_app": "testapp",
                "install": {"type": "script"},
            }
            with open(os.path.join(extra_folder, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(manifest_content, handle)

            res = validate_app_manifest(extra_folder, is_extra=True, parent_app_id="testapp")
            self.assertFalse(res["valid"])
            self.assertTrue(any("nested" in err.lower() for err in res["errors"]))

    def test_builder_creates_extra_package(self):
        """create_app_package must scaffold extras under <parent>/extras/<extra_id>/."""
        with tempfile.TemporaryDirectory() as temp_dir:
            parent_dir = os.path.join(temp_dir, "utilidades", "my_app")
            os.makedirs(parent_dir, exist_ok=True)
            with open(os.path.join(parent_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {"id": "my_app", "name": "My App", "category": "utilidades", "priority": 3},
                    handle,
                )

            extra_dir = create_app_package(
                app_id="my_plugin",
                name="My Plugin",
                category="utilidades",
                install_type="script",
                priority=3,
                is_extra=True,
                parent_app_id="my_app",
                apps_base_dir=temp_dir,
            )

            expected_extra_path = os.path.join(
                temp_dir, "utilidades", "my_app", "extras", "my_plugin"
            )
            self.assertEqual(extra_dir, expected_extra_path)
            self.assertTrue(os.path.exists(os.path.join(expected_extra_path, "manifest.json")))

            with open(os.path.join(expected_extra_path, "manifest.json"), "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
            self.assertEqual(manifest["id"], "my_plugin")
            self.assertEqual(manifest["parent_app"], "my_app")


if __name__ == "__main__":
    unittest.main()
