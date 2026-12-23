"""Unit tests for the modular TUI engine (primitives, menus, and tree selector)."""

import io
import unittest
from unittest.mock import patch

from src.core.console import ConsoleWriter
from src.core.tui import (
    calculate_viewport,
    run_tui_app_selector,
    tui_confirm,
    tui_input_box,
    tui_multi_checkbox,
    tui_radio_select,
    tui_select_menu,
)


class TestTUIViewport(unittest.TestCase):
    """Verify sliding-window viewport calculations across list sizes and boundaries."""

    def test_calculate_viewport_small_list(self):
        """Lists shorter than visible_height must display all items from index 0."""
        self.assertEqual(calculate_viewport(4, 10, 15, previous_start=0), (0, 10))

    def test_calculate_viewport_scroll_down_and_up(self):
        """Viewport must scroll smoothly when cursor moves past top or bottom edges."""
        start_idx, end_idx = calculate_viewport(25, 100, 20, previous_start=0)
        self.assertEqual((start_idx, end_idx), (6, 26))

        start_up, end_up = calculate_viewport(5, 100, 20, previous_start=15)
        self.assertEqual((start_up, end_up), (5, 25))

    def test_calculate_viewport_boundary_top_and_bottom(self):
        """Boundary indices 0 and N-1 must clamp strictly inside [0, total_items]."""
        self.assertEqual(calculate_viewport(0, 50, 10, previous_start=0), (0, 10))
        self.assertEqual(calculate_viewport(49, 50, 10, previous_start=30), (40, 50))


class TestTUIMenus(unittest.TestCase):
    """Verify select menu, radio selector, multi-checkbox, input box, and confirm."""

    @patch("src.core.tui.read_key", side_effect=["DOWN", "ENTER"])
    def test_tui_select_menu_navigates_and_returns_item(self, _mock_key):
        """Pressing DOWN then ENTER must return the second option."""
        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)
        options = [
            {"label": "First", "badge": "WINGET", "value": "first"},
            {"label": "Second", "badge": "CHOCO", "value": "second"},
        ]
        chosen = tui_select_menu("Pick", options, console=writer)
        self.assertEqual(chosen["value"], "second")

    @patch("src.core.tui.read_key", side_effect=["ENTER"])
    def test_tui_radio_select_honors_default_value(self, _mock_key):
        """Radio selector must pre-focus the option matching default_value."""
        writer = ConsoleWriter(stream=io.StringIO())
        options = [
            {"label": "Low", "value": 1},
            {"label": "High", "value": 2},
        ]
        chosen = tui_radio_select("Priority", options, default_value=2, console=writer)
        self.assertEqual(chosen["value"], 2)

    @patch("src.core.tui.read_key", side_effect=["SPACE", "DOWN", "SPACE", "ENTER"])
    def test_tui_multi_checkbox_toggles_and_returns_selected(self, _mock_key):
        """Toggling two items with SPACE must return both raw objects on ENTER."""
        writer = ConsoleWriter(stream=io.StringIO())
        items = [{"label": "A", "selected": False, "raw": "a"}, {"label": "B", "selected": False, "raw": "b"}]
        selected = tui_multi_checkbox("Select", items, console=writer)
        self.assertEqual(selected, ["a", "b"])

    @patch("src.core.tui.read_key", side_effect=["RIGHT", "ENTER"])
    def test_tui_confirm_and_input_box(self, _mock_key):
        """Confirm toggles Yes/No with arrows; input_box falls back to default on blank."""
        writer = ConsoleWriter(stream=io.StringIO())
        self.assertFalse(tui_confirm("Confirm", "Proceed?", default_yes=True, console=writer))
        self.assertEqual(
            tui_input_box("Name", "Enter name:", default_val="demo", console=writer, input_fn=lambda: ""),
            "demo",
        )


class TestTUIAppSelector(unittest.TestCase):
    """Verify hierarchical app/extra selection and disabled-item protection."""

    def setUp(self):
        self.mock_apps = [
            {
                "folder_path": "apps/ux_ui/active_app",
                "manifest": {
                    "id": "active_app",
                    "name": "Active App",
                    "category": "ux_ui",
                    "priority": 0,
                },
                "extras": [
                    {
                        "folder_path": "apps/ux_ui/active_app/extras/ext1",
                        "manifest": {"id": "ext1", "name": "Extra 1", "category": "ux_ui", "priority": 0},
                    }
                ],
            },
            {
                "folder_path": "apps/vms/disabled_app",
                "manifest": {
                    "id": "disabled_app",
                    "name": "Disabled App",
                    "category": "vms",
                    "priority": 2,
                    "disabled": True,
                    "disabled_reason": "Requires manual installer",
                },
            },
        ]

    @patch("src.core.tui_selector.read_key", side_effect=["ENTER"])
    def test_disabled_app_not_selected_by_default(self, _mock_key):
        """Disabled apps must remain unselected by default when pressing ENTER."""
        writer = ConsoleWriter(stream=io.StringIO())
        selected = run_tui_app_selector(self.mock_apps, console=writer)
        selected_ids = [item["manifest"]["id"] for item in selected]
        self.assertIn("active_app", selected_ids)
        self.assertIn("ext1", selected_ids)
        self.assertNotIn("disabled_app", selected_ids)

    @patch("src.core.tui_selector.read_key", side_effect=["A", "ENTER"])
    def test_select_all_ignores_disabled_apps(self, _mock_key):
        """Pressing 'A' (Select All) must never enable disabled applications."""
        writer = ConsoleWriter(stream=io.StringIO())
        selected = run_tui_app_selector(self.mock_apps, console=writer)
        selected_ids = [item["manifest"]["id"] for item in selected]
        self.assertIn("active_app", selected_ids)
        self.assertNotIn("disabled_app", selected_ids)

    @patch("src.core.tui_selector.read_key", side_effect=["DOWN", "DOWN", "DOWN", "DOWN", "SPACE", "ENTER"])
    def test_space_on_disabled_app_does_not_toggle(self, _mock_key):
        """Pressing SPACE on a disabled app must leave it unselected."""
        writer = ConsoleWriter(stream=io.StringIO())
        selected = run_tui_app_selector(self.mock_apps, console=writer)
        selected_ids = [item["manifest"]["id"] for item in selected]
        self.assertNotIn("disabled_app", selected_ids)


if __name__ == "__main__":
    unittest.main()
