"""Sandboxed unit tests for modular application scaffolding (app_scaffolder / app_builder)."""

import json
import os
import tempfile
import unittest

from src.core.app_builder import create_app_package, get_existing_apps


class TestAppBuilder(unittest.TestCase):
    """Verify package scaffolding for Winget apps, local installers, and discovery."""

    def test_create_app_package_winget_with_files_and_hook(self):
        """Scaffolding a Winget app with dotfiles and commands writes manifest, files/, and hook."""
        with tempfile.TemporaryDirectory() as temp_dir:
            imported_src = os.path.join(temp_dir, "host.cfg")
            with open(imported_src, "w", encoding="utf-8") as handle:
                handle.write("host_value=1")

            out_dir = create_app_package(
                app_id="brave_test",
                name="Brave Browser Test",
                category="navegadores",
                install_type="winget",
                winget_id="Brave.Brave",
                priority=3,
                depends_on=[],
                has_direct_config=True,
                config_files=[
                    {
                        "source": "bookmarks.html",
                        "destination": "$HOME/bookmarks.html",
                        "create_backup": True,
                    }
                ],
                config_commands=["Write-Host 'configured'"],
                files_to_copy={"bookmarks.html": "<html>bookmarks</html>"},
                imported_files_map={imported_src: "imported.cfg"},
                apps_base_dir=temp_dir,
            )

            manifest_file = os.path.join(out_dir, "manifest.json")
            self.assertTrue(os.path.exists(manifest_file))
            with open(manifest_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)

            self.assertEqual(data["id"], "brave_test")
            self.assertEqual(data["category"], "navegadores")
            self.assertEqual(data["priority"], 3)
            self.assertEqual(data["install"]["type"], "winget")
            self.assertEqual(data["install"]["package_id"], "Brave.Brave")
            self.assertTrue(os.path.exists(os.path.join(out_dir, "files", "bookmarks.html")))
            self.assertTrue(os.path.exists(os.path.join(out_dir, "files", "imported.cfg")))
            self.assertTrue(os.path.exists(os.path.join(out_dir, "configure.ps1")))

            discovered = get_existing_apps(temp_dir)
            self.assertEqual(len(discovered), 1)
            self.assertEqual(discovered[0]["id"], "brave_test")

    def test_create_app_package_local_installer(self):
        """Scaffolding a local EXE installer preserves package_id, args, and depends_on."""
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = create_app_package(
                app_id="local_tool",
                name="Local Tool",
                category="utilidades",
                install_type="exe",
                package_id="tool_setup.exe",
                args="/S",
                priority=3,
                depends_on=["powershell"],
                has_direct_config=False,
                apps_base_dir=temp_dir,
            )

            with open(os.path.join(out_dir, "manifest.json"), "r", encoding="utf-8") as handle:
                data = json.load(handle)

            self.assertEqual(data["id"], "local_tool")
            self.assertEqual(data["install"]["type"], "exe")
            self.assertEqual(data["install"]["package_id"], "tool_setup.exe")
            self.assertEqual(data["depends_on"], ["powershell"])


if __name__ == "__main__":
    unittest.main()
