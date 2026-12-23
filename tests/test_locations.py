"""Unit tests for declarative storage locations and drive env-var export."""

import os
import tempfile
import unittest
from unittest.mock import patch

from src.core.locations import (
    add_custom_location,
    export_location_env_vars,
    load_locations,
    prompt_all_locations,
    select_best_default_drive,
)


class TestLocations(unittest.TestCase):
    """Verify location persistence, drive selection, and environment exports."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_file = os.path.join(self.temp_dir.name, "locations.json")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_load_default_locations(self):
        """Missing config file must return the 3 canonical default locations."""
        # Act
        locs = load_locations(self.config_file)

        # Assert
        self.assertEqual(len(locs), 3)
        ids = [loc["id"] for loc in locs]
        self.assertEqual(ids, ["apps", "games", "data"])

    def test_save_and_update_custom_location(self):
        """Adding and updating a custom location must persist cleanly."""
        # Act: add new location
        added = add_custom_location(
            loc_id="vms",
            name="Virtual Machines & Containers",
            description="Disks for WSL2, VMware, and VirtualBox",
            env_var="DRIVE_VMS",
            preferred_drive="D",
            fallback_drive="C",
            target_subpath="VMs",
            config_path=self.config_file,
        )
        self.assertTrue(added)

        # Act: update existing location
        updated = add_custom_location(
            loc_id="vms",
            name="VMs Updated",
            description="Updated disk pool",
            env_var="DRIVE_VMS",
            preferred_drive="E:",
            fallback_drive="C:",
            target_subpath="VMs",
            config_path=self.config_file,
        )
        self.assertTrue(updated)

        # Assert
        reloaded = load_locations(self.config_file)
        self.assertEqual(len(reloaded), 4)
        vms_loc = next(loc for loc in reloaded if loc["id"] == "vms")
        self.assertEqual(vms_loc["name"], "VMs Updated")
        self.assertEqual(vms_loc["preferred_drive"], "E:")

    def test_select_best_default_drive(self):
        """Preferred drive wins when mounted; otherwise fallback or C: is chosen."""
        # Arrange
        mock_drives = [
            {"letter": "C:", "free_gb": 50.0},
            {"letter": "D:", "free_gb": 100.0},
        ]

        # Act & Assert
        self.assertEqual(select_best_default_drive("J:", "C:", mock_drives), "C:")
        self.assertEqual(select_best_default_drive("D:", "C:", mock_drives), "D:")
        self.assertEqual(select_best_default_drive("X:", "Y:", mock_drives), "C:")

    @patch("src.core.locations.detect_system_drives")
    def test_prompt_all_locations_non_interactive_and_cli_override(self, mock_drives):
        """Non-interactive mode applies CLI overrides and falls back to defaults."""
        # Arrange
        mock_drives.return_value = [
            {"letter": "C:", "free_gb": 50.0, "path": "C:\\"},
            {"letter": "D:", "free_gb": 200.0, "path": "D:\\"},
        ]

        # Act
        chosen = prompt_all_locations(
            cli_overrides={"games": "D"},
            interactive=False,
            config_path=self.config_file,
        )

        # Assert
        self.assertEqual(chosen["apps"], "C:")
        self.assertEqual(chosen["games"], "D:")
        self.assertEqual(chosen["data"], "C:")

    def test_export_location_env_vars(self):
        """Exporting drives must populate DRIVE_*, TARGET_DRIVE*, and DOCUMENTS."""
        # Arrange
        orig_env = dict(os.environ)
        try:
            selected = {"apps": "A:", "games": "J:", "data": "A:"}

            # Act
            export_location_env_vars(selected, config_path=self.config_file)

            # Assert
            self.assertEqual(os.environ.get("DRIVE_APPS"), "A:")
            self.assertEqual(os.environ.get("DRIVE_GAMES"), "J:")
            self.assertEqual(os.environ.get("DRIVE_DATA"), "A:")
            self.assertEqual(os.environ.get("TARGET_DRIVE"), "A:")
            self.assertEqual(os.environ.get("TARGET_DRIVE_APPS"), "A:")
            self.assertEqual(os.environ.get("DOCUMENTS"), r"A:\Data\Documents")
        finally:
            os.environ.clear()
            os.environ.update(orig_env)


if __name__ == "__main__":
    unittest.main()
