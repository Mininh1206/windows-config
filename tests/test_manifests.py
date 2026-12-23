"""Unit tests validating schema and file integrity across all apps/ manifests."""

import json
import os
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APPS_DIR = os.path.join(PROJECT_ROOT, "apps")

REQUIRED_TOP_KEYS = ["id", "name", "category", "install", "requirements", "config"]
REQUIRED_INSTALL_KEYS = ["type"]
VALID_CATEGORIES = [
    "ux_ui",
    "ides",
    "frameworks",
    "herramientas",
    "vms",
    "agil",
    "navegadores",
    "utilidades",
    "juegos",
]
VALID_INSTALL_TYPES = [
    "winget",
    "exe",
    "msi",
    "zip",
    "portable",
    "script",
    "choco",
    "scoop",
    "cargo",
    "ptr",
    "none",
]


class TestManifestIntegrity(unittest.TestCase):
    """Verify every manifest under apps/ complies with the repository contract."""

    def get_all_manifest_paths(self):
        """Return absolute paths for all manifest.json files in the catalog."""
        paths = []
        for root, _dirs, files in os.walk(APPS_DIR):
            if "manifest.json" in files:
                paths.append(os.path.join(root, "manifest.json"))
        return paths

    def test_manifests_exist(self):
        """Catalog must contain at least one application manifest."""
        manifests = self.get_all_manifest_paths()
        self.assertGreater(len(manifests), 0, "No manifests found under apps/")

    def test_manifest_schema_and_types(self):
        """Every manifest must satisfy schema keys, categories, DAG refs, and files."""
        manifests = self.get_all_manifest_paths()
        all_app_ids = set()

        for m_path in manifests:
            with open(m_path, "r", encoding="utf-8") as handle:
                all_app_ids.add(json.load(handle).get("id"))

        for m_path in manifests:
            with self.subTest(manifest=m_path):
                with open(m_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)

                for key in REQUIRED_TOP_KEYS:
                    self.assertIn(key, data, f"Missing key '{key}' in {m_path}")

                self.assertIn(
                    data["category"],
                    VALID_CATEGORIES,
                    f"Invalid category '{data['category']}' in {m_path}",
                )

                if "priority" in data:
                    self.assertIsInstance(data["priority"], int)
                    self.assertGreaterEqual(data["priority"], 0)

                if "disabled" in data:
                    self.assertIsInstance(data["disabled"], bool)
                if "disabled_reason" in data and data["disabled_reason"] is not None:
                    self.assertIsInstance(data["disabled_reason"], str)

                if "depends_on" in data:
                    self.assertIsInstance(data["depends_on"], list)
                    for dep in data["depends_on"]:
                        self.assertIn(
                            dep,
                            all_app_ids,
                            f"Dependency '{dep}' in {m_path} does not exist in catalog",
                        )

                install = data["install"]
                for ikey in REQUIRED_INSTALL_KEYS:
                    self.assertIn(ikey, install, f"Missing install.'{ikey}' in {m_path}")
                self.assertIn(
                    install["type"],
                    VALID_INSTALL_TYPES,
                    f"Invalid install type '{install['type']}' in {m_path}",
                )

                config = data["config"]
                self.assertIn("has_direct_config", config, f"Missing config.has_direct_config in {m_path}")
                self.assertIsInstance(config["has_direct_config"], bool)

                for cmd in config.get("commands", []):
                    self.assertNotIn(
                        "$PSScriptRoot",
                        cmd,
                        f"Command in {m_path} contains unresolved '$PSScriptRoot': '{cmd}'",
                    )

                if config.get("has_direct_config") and "files" in config:
                    files_dir = os.path.join(os.path.dirname(m_path), "files")
                    for file_rule in config["files"]:
                        src_name = file_rule.get("source")
                        expected_file = os.path.join(files_dir, src_name)
                        self.assertTrue(
                            os.path.exists(expected_file),
                            f"Source file '{src_name}' missing in {files_dir}",
                        )


if __name__ == "__main__":
    unittest.main()
