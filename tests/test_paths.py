"""Unit tests for unified path resolution, traversal guards, and PowerShell escaping."""

import os
import tempfile
import unittest

from src.core.paths import (
    escape_powershell_single_quoted,
    resolve_path_vars,
    safe_join_within,
)


class TestPaths(unittest.TestCase):
    """Verify environment variable expansion, sandbox path guards, and escaping."""

    def test_resolve_path_vars_expands_drive_and_env_tokens(self):
        """Drive aliases, PowerShell env tokens, and Windows %VAR% should resolve cleanly."""
        # Arrange: isolate environment variables so the test is deterministic
        orig_env = dict(os.environ)
        try:
            os.environ["USERPROFILE"] = r"C:\Users\TestUser"
            os.environ["DOCUMENTS"] = r"D:\TestUser\Documents"
            os.environ["DRIVE_APPS"] = "A:"
            os.environ["DRIVE_GAMES"] = "J:"
            os.environ["DRIVE_DATA"] = "D:"
            os.environ["CUSTOM_APP_DIR"] = r"C:\CustomApps"

            # Act & Assert
            self.assertEqual(resolve_path_vars(""), "")
            self.assertEqual(
                resolve_path_vars("$HOME/AppData/Roaming"),
                os.path.normpath(r"C:\Users\TestUser\AppData\Roaming"),
            )
            self.assertEqual(
                resolve_path_vars("$env:DOCUMENTS/PowerShell"),
                os.path.normpath(r"D:\TestUser\Documents\PowerShell"),
            )
            self.assertEqual(
                resolve_path_vars("${env:CUSTOM_APP_DIR}/bin"),
                os.path.normpath(r"C:\CustomApps\bin"),
            )
            self.assertEqual(
                resolve_path_vars("$DRIVE_APPS/Apps"),
                os.path.normpath(r"A:\Apps"),
            )
            self.assertEqual(
                resolve_path_vars("$DRIVE_GAMES/SteamLibrary"),
                os.path.normpath(r"J:\SteamLibrary"),
            )
            self.assertEqual(
                resolve_path_vars("$DRIVE_DATA/Data"),
                os.path.normpath(r"D:\Data"),
            )
        finally:
            os.environ.clear()
            os.environ.update(orig_env)

    def test_safe_join_within_allows_nested_relative_path(self):
        """A relative path staying inside base_dir must resolve without error."""
        # Arrange
        with tempfile.TemporaryDirectory() as base_dir:
            # Act
            resolved = safe_join_within(base_dir, os.path.join("subdir", "config.json"))

            # Assert
            expected = os.path.abspath(os.path.join(base_dir, "subdir", "config.json"))
            self.assertEqual(resolved, expected)

    def test_safe_join_within_blocks_path_traversal(self):
        """Relative parent escapes, empty inputs, and external paths must raise ValueError."""
        # Arrange
        with tempfile.TemporaryDirectory() as base_dir:
            # Act & Assert: empty arguments
            with self.assertRaises(ValueError):
                safe_join_within("", "file.txt")
            with self.assertRaises(ValueError):
                safe_join_within(base_dir, "")

            # Act & Assert: parent directory traversal
            with self.assertRaises(ValueError):
                safe_join_within(base_dir, os.path.join("..", "outside.txt"))

            # Act & Assert: absolute path outside the base directory
            with self.assertRaises(ValueError):
                safe_join_within(base_dir, r"C:\Windows\System32\cmd.exe")

            # Act & Assert: different Windows drive triggers commonpath ValueError
            with self.assertRaises(ValueError):
                safe_join_within(r"A:\sandbox\files", r"Z:\other\secret.txt")

    def test_resolve_path_vars_falls_back_when_documents_unset(self):
        """When DOCUMENTS is unset, resolve_path_vars falls back to registry or HOME."""
        # Arrange
        orig_env = dict(os.environ)
        try:
            os.environ.pop("DOCUMENTS", None)
            os.environ["USERPROFILE"] = r"C:\Users\FallbackUser"

            # Act
            resolved = resolve_path_vars("$env:DOCUMENTS/PowerShell")

            # Assert: resolves cleanly without leaving $env:DOCUMENTS unexpanded
            self.assertNotIn("$env:DOCUMENTS", resolved)
            self.assertTrue(resolved.endswith("PowerShell"))
        finally:
            os.environ.clear()
            os.environ.update(orig_env)

    def test_escape_powershell_single_quoted_doubles_apostrophes(self):
        """Single quotes must be doubled to prevent PowerShell command injection."""
        # Arrange
        unsafe_value = "O'Brien'; Start-Process calc; '"

        # Act
        escaped = escape_powershell_single_quoted(unsafe_value)

        # Assert
        self.assertEqual(escaped, "O''Brien''; Start-Process calc; ''")


if __name__ == "__main__":
    unittest.main()
