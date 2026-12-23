"""Sandboxed unit tests for interactive TUI wizards (app_wizard and app_wizard_extras)."""

import io
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.core.app_wizard import interactive_create_app
from src.core.app_wizard_extras import (
    interactive_create_extra,
    interactive_manage_locations,
)
from src.core.console import ConsoleWriter


class TestInteractiveWizards(unittest.TestCase):
    """Verify end-to-end TUI wizard flows with mocked keyboard/menu prompts in a sandbox."""

    @patch("src.core.app_wizard.read_key", return_value="ENTER")
    @patch("src.core.app_wizard.subprocess.run", return_value=MagicMock(returncode=0, stdout="", stderr=""))
    @patch("src.core.app_wizard.tui_confirm", side_effect=[False])
    @patch("src.core.app_wizard.tui_multi_checkbox", return_value=[])
    @patch("src.core.app_wizard.tui_radio_select")
    @patch("src.core.app_wizard.tui_select_menu")
    @patch("src.core.app_wizard.tui_input_box", side_effect=["DemoTool", "demotool"])
    @patch("src.core.app_wizard.search_all_repositories")
    def test_interactive_create_app_winget_flow_sandboxed(
        self,
        mock_search,
        _mock_input,
        mock_select,
        mock_radio,
        _mock_multi,
        _mock_confirm,
        _mock_subproc,
        _mock_key,
    ):
        """Completing the app creation wizard must scaffold manifest.json in the sandbox."""
        mock_search.return_value = [
            {"source": "winget", "name": "DemoTool", "id": "Demo.Tool", "version": "1.0.0"}
        ]
        mock_select.return_value = {"value": mock_search.return_value[0]}
        mock_radio.side_effect = [
            {"value": "utilidades"},
            {"value": 3},
            {"value": "apps"},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            apps_dir = os.path.join(tmp, "apps")
            os.makedirs(apps_dir, exist_ok=True)
            writer = ConsoleWriter(stream=io.StringIO())

            interactive_create_app(apps_base_dir=apps_dir, console=writer)

            manifest_path = os.path.join(apps_dir, "utilidades", "demotool", "manifest.json")
            self.assertTrue(os.path.exists(manifest_path))
            with open(manifest_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(data["install"]["package_id"], "Demo.Tool")

    @patch("src.core.app_wizard_extras.read_key", return_value="ENTER")
    @patch("src.core.app_wizard_extras.tui_confirm", return_value=False)
    @patch("src.core.app_wizard_extras.tui_input_box", side_effect=["My Plugin", "my_plugin", "Pkg.Id"])
    @patch("src.core.app_wizard_extras.tui_select_menu")
    def test_interactive_create_extra_flow_sandboxed(
        self,
        mock_select,
        _mock_input,
        _mock_confirm,
        _mock_key,
    ):
        """Completing the extra creation wizard must scaffold under parent/extras/<id>/."""
        with tempfile.TemporaryDirectory() as tmp:
            parent_dir = os.path.join(tmp, "utilidades", "parent_app")
            os.makedirs(parent_dir, exist_ok=True)
            with open(os.path.join(parent_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump({"id": "parent_app", "name": "Parent App", "category": "utilidades"}, handle)

            mock_select.side_effect = [
                {"value": {"id": "parent_app", "name": "Parent App", "category": "utilidades", "folder_path": parent_dir}},
                {"value": "winget"},
            ]
            writer = ConsoleWriter(stream=io.StringIO())

            interactive_create_extra(apps_base_dir=tmp, console=writer)

            extra_manifest = os.path.join(parent_dir, "extras", "my_plugin", "manifest.json")
            self.assertTrue(os.path.exists(extra_manifest))

    @patch("src.core.app_wizard_extras.read_key", return_value="ENTER")
    @patch("src.core.app_wizard_extras.add_custom_location", return_value=True)
    @patch("src.core.app_wizard_extras.tui_input_box", side_effect=["vms", "VM Drive", "VMs", "DRIVE_VMS", "D:", "VMs"])
    @patch("src.core.app_wizard_extras.tui_select_menu", side_effect=[{"value": "apps"}, {"value": "__add_new__"}, None])
    @patch("src.core.app_wizard_extras.load_locations", return_value=[{"id": "apps", "name": "Apps", "env_var": "DRIVE_APPS", "preferred_drive": "A:", "description": "Apps", "target_subpath": "Apps"}])
    def test_interactive_manage_locations_view_and_add(
        self,
        _mock_load,
        _mock_select,
        _mock_input,
        mock_add,
        _mock_key,
    ):
        """Location manager must support inspecting an existing entry and adding a new one."""
        writer = ConsoleWriter(stream=io.StringIO())
        interactive_manage_locations(console=writer)
        mock_add.assert_called_once()


if __name__ == "__main__":
    unittest.main()
