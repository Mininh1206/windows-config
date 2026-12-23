"""Unit tests for terminal UI banners, diagnostics, progress bars, and tables."""

import io
import unittest

from src.core.console import ConsoleWriter
from src.core.ui import (
    finish_progress_item,
    print_app_badge,
    print_banner,
    print_diagnostics_card,
    print_summary_table,
    render_dual_progress,
    render_progress_bar,
)


class TestUIProgress(unittest.TestCase):
    """Verify ANSI rendering through an injected ConsoleWriter buffer."""

    def test_render_dual_progress_and_wrapper_output(self):
        """Dual progress bar and single-bar wrapper must emit percentages and names."""
        # Arrange
        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)

        # Act
        render_dual_progress(
            global_current=5,
            global_total=10,
            app_name="Git for Windows",
            local_step=2,
            total_local_steps=4,
            step_desc="Downloading package...",
            phase_name="Phase 1: Tools",
            console=writer,
        )
        render_progress_bar(6, 10, "Git for Windows", "Configuring...", console=writer)

        # Assert
        output = buf.getvalue()
        self.assertIn("50%", output)
        self.assertIn("(5/10 Apps)", output)
        self.assertIn("Git for Windows", output)
        self.assertIn("Downloading package...", output)

    def test_finish_progress_item_badges(self):
        """Each completion state must emit the corresponding English status badge."""
        # Arrange
        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)

        # Act & Assert: new install
        finish_progress_item("App1", success=True, already_installed=False, was_configured=True, console=writer)
        self.assertIn("OK (NEW)", buf.getvalue())

        # Act & Assert: already installed + configured
        buf.truncate(0)
        buf.seek(0)
        finish_progress_item("App2", success=True, already_installed=True, was_configured=True, console=writer)
        self.assertIn("OK (CONFIGURED)", buf.getvalue())

        # Act & Assert: already installed, no config needed
        buf.truncate(0)
        buf.seek(0)
        finish_progress_item("App3", success=True, already_installed=True, was_configured=False, console=writer)
        self.assertIn("ALREADY INSTALLED", buf.getvalue())

        # Act & Assert: error
        buf.truncate(0)
        buf.seek(0)
        finish_progress_item("App4", success=False, already_installed=False, was_configured=False, console=writer)
        self.assertIn("ERROR", buf.getvalue())

    def test_banner_diagnostics_and_summary_table(self):
        """Banner, diagnostics card, badges, and summary table must render cleanly."""
        # Arrange
        buf = io.StringIO()
        writer = ConsoleWriter(stream=buf)

        # Act
        print_banner(console=writer)
        print_diagnostics_card(
            {
                "OSName": "Windows 11",
                "OSVersion": "10.0.26100",
                "CPUName": "AMD Ryzen",
                "TotalRAM_GB": "32.0",
                "FreeRAM_GB": "20.0",
                "DrivesMap": {"apps": "A:", "games": "J:"},
                "IsAdmin": True,
            },
            console=writer,
        )
        print_summary_table(
            [
                {"Application": "Git", "Installed": "Yes (New)", "Configured": "Yes", "Status": "CONFIGURED"},
                {"Application": "Dry", "Installed": "Simulated", "Configured": "N/A", "Status": "SIMULATED"},
            ],
            console=writer,
        )

        # Assert
        output = buf.getvalue()
        self.assertIn("WINDOWS 11 CONFIGURATOR", output)
        self.assertIn("SYSTEM DIAGNOSTICS", output)
        self.assertIn("FINAL EXECUTION SUMMARY", output)
        self.assertIn("CONFIGURED", print_app_badge("CONFIGURED"))
        self.assertIn("ERROR", print_app_badge("ERROR"))


if __name__ == "__main__":
    unittest.main()
