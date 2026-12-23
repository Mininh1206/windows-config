"""Unit tests for the DAG dependency resolver and priority ordering engine."""

import unittest

from src.core.dag import resolve_app_dependencies_and_order


class TestDAGResolution(unittest.TestCase):
    """Verify explicit, implicit, transitive, and cyclic dependency resolution."""

    def setUp(self):
        self.catalog = [
            {
                "folder_path": "apps/ux_ui/powershell",
                "manifest": {
                    "id": "powershell",
                    "name": "PowerShell 7",
                    "priority": 0,
                    "depends_on": ["ohmyposh", "everything"],
                },
            },
            {
                "folder_path": "apps/ux_ui/ohmyposh",
                "manifest": {
                    "id": "ohmyposh",
                    "name": "Oh My Posh",
                    "priority": 0,
                    "depends_on": [],
                },
            },
            {
                "folder_path": "apps/utilidades/everything",
                "manifest": {
                    "id": "everything",
                    "name": "Everything",
                    "priority": 0,
                    "depends_on": [],
                },
            },
            {
                "folder_path": "apps/utilidades/powertoys",
                "manifest": {
                    "id": "powertoys",
                    "name": "PowerToys",
                    "priority": 3,
                    "depends_on": ["everything"],
                },
            },
        ]

    def test_auto_include_dependencies(self):
        """Selecting powertoys must automatically include and order everything first."""
        # Arrange
        selected = [item for item in self.catalog if item["manifest"]["id"] == "powertoys"]

        # Act
        resolved = resolve_app_dependencies_and_order(selected, self.catalog)
        resolved_ids = [item["manifest"]["id"] for item in resolved]

        # Assert
        self.assertIn("powertoys", resolved_ids)
        self.assertIn("everything", resolved_ids)
        self.assertLess(resolved_ids.index("everything"), resolved_ids.index("powertoys"))

    def test_powershell_order(self):
        """PowerShell prerequisites must always appear before PowerShell itself."""
        # Arrange
        selected = [item for item in self.catalog if item["manifest"]["id"] == "powershell"]

        # Act
        resolved = resolve_app_dependencies_and_order(selected, self.catalog)
        resolved_ids = [item["manifest"]["id"] for item in resolved]

        # Assert
        self.assertLess(resolved_ids.index("ohmyposh"), resolved_ids.index("powershell"))
        self.assertLess(resolved_ids.index("everything"), resolved_ids.index("powershell"))

    def test_implicit_package_manager_dependencies(self):
        """Extras must pull their parent app and required package managers transitively."""
        # Arrange
        catalog_with_managers = [
            {"folder_path": "apps/herramientas/chocolatey", "manifest": {"id": "chocolatey", "priority": 0}},
            {"folder_path": "apps/herramientas/cargo_binstall", "manifest": {"id": "cargo_binstall", "priority": 1}},
            {"folder_path": "apps/herramientas/ptr", "manifest": {"id": "ptr", "priority": 2, "depends_on": ["cargo_binstall"]}},
            {"folder_path": "apps/utilidades/powertoys", "manifest": {"id": "powertoys", "priority": 3}},
            {
                "folder_path": "apps/utilidades/powertoys/extras/process_killer",
                "manifest": {
                    "id": "powertoys_process_killer",
                    "priority": 3,
                    "parent_app": "powertoys",
                    "install": {"type": "ptr", "package_id": "ProcessKiller"},
                },
            },
            {
                "folder_path": "apps/utilidades/powertoys/extras/everything",
                "manifest": {
                    "id": "powertoys_everything",
                    "priority": 3,
                    "parent_app": "powertoys",
                    "install": {"type": "choco", "package_id": "everythingpowertoys"},
                },
            },
        ]

        # Act: ptr-based extra pulls parent powertoys, ptr, and cargo_binstall
        resolved = resolve_app_dependencies_and_order([catalog_with_managers[4]], catalog_with_managers)
        resolved_ids = [item["manifest"]["id"] for item in resolved]

        # Assert
        self.assertIn("powertoys", resolved_ids)
        self.assertIn("ptr", resolved_ids)
        self.assertIn("cargo_binstall", resolved_ids)
        self.assertIn("powertoys_process_killer", resolved_ids)
        self.assertLess(resolved_ids.index("cargo_binstall"), resolved_ids.index("ptr"))
        self.assertLess(resolved_ids.index("ptr"), resolved_ids.index("powertoys_process_killer"))
        self.assertLess(resolved_ids.index("powertoys"), resolved_ids.index("powertoys_process_killer"))

        # Act: choco-based extra pulls parent powertoys and chocolatey
        resolved_choco = resolve_app_dependencies_and_order([catalog_with_managers[5]], catalog_with_managers)
        resolved_choco_ids = [item["manifest"]["id"] for item in resolved_choco]

        # Assert
        self.assertIn("powertoys", resolved_choco_ids)
        self.assertIn("chocolatey", resolved_choco_ids)
        self.assertIn("powertoys_everything", resolved_choco_ids)
        self.assertLess(resolved_choco_ids.index("chocolatey"), resolved_choco_ids.index("powertoys_everything"))
        self.assertLess(resolved_choco_ids.index("powertoys"), resolved_choco_ids.index("powertoys_everything"))

    def test_flutter_dependency_order(self):
        """Android Studio and Visual Studio must precede Flutter in the resolved DAG."""
        # Arrange
        flutter_catalog = [
            {"folder_path": "apps/herramientas/git", "manifest": {"id": "git", "priority": 0}},
            {"folder_path": "apps/herramientas/chocolatey", "manifest": {"id": "chocolatey", "priority": 0}},
            {"folder_path": "apps/ides/android_studio", "manifest": {"id": "android_studio", "priority": 2}},
            {"folder_path": "apps/ides/visual_studio_community", "manifest": {"id": "visual_studio_community", "priority": 2}},
            {
                "folder_path": "apps/frameworks/flutter",
                "manifest": {
                    "id": "flutter",
                    "priority": 1,
                    "depends_on": ["git", "chocolatey", "android_studio", "visual_studio_community"],
                },
            },
        ]

        # Act
        selected = [item for item in flutter_catalog if item["manifest"]["id"] == "flutter"]
        resolved = resolve_app_dependencies_and_order(selected, flutter_catalog)
        resolved_ids = [item["manifest"]["id"] for item in resolved]

        # Assert
        for expected in ("git", "chocolatey", "android_studio", "visual_studio_community", "flutter"):
            self.assertIn(expected, resolved_ids)
        self.assertLess(resolved_ids.index("android_studio"), resolved_ids.index("flutter"))
        self.assertLess(resolved_ids.index("visual_studio_community"), resolved_ids.index("flutter"))

    def test_cycle_protection_does_not_recurse_infinitely(self):
        """Circular dependencies must terminate cleanly without raising RecursionError."""
        # Arrange
        cyclic_catalog = [
            {"folder_path": "apps/a", "manifest": {"id": "app_a", "priority": 1, "depends_on": ["app_b"]}},
            {"folder_path": "apps/b", "manifest": {"id": "app_b", "priority": 1, "depends_on": ["app_a"]}},
        ]

        # Act
        resolved = resolve_app_dependencies_and_order([cyclic_catalog[0]], cyclic_catalog)
        resolved_ids = [item["manifest"]["id"] for item in resolved]

        # Assert
        self.assertEqual(set(resolved_ids), {"app_a", "app_b"})


if __name__ == "__main__":
    unittest.main()
