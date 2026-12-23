"""Unit tests for installer orchestration, strategies, detection, and env refresh."""

import os
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch

from src.core.installer import (
    install_app,
    is_app_installed_advanced,
    refresh_environment,
)


class TestInstaller(unittest.TestCase):
    """Verify all installation strategies, fallbacks, detection, and env refresh."""

    def test_install_app_script_and_none_types(self):
        """Script and none install types must succeed without spawning installers."""
        for inst_type in ("script", "none"):
            manifest = {"id": f"app_{inst_type}", "name": "Test App", "install": {"type": inst_type}}
            success, already_installed = install_app(manifest, installers_dir="dummy", log=MagicMock())
            self.assertTrue(success)
            self.assertFalse(already_installed)

    def test_install_app_dry_run(self):
        """Dry-run mode must report simulated success without installing."""
        manifest = {"id": "dry_app", "name": "Dry App", "install": {"type": "winget", "winget_id": "Test.App"}}
        with patch("src.core.installer.is_app_installed_advanced", return_value=False):
            success, already_installed = install_app(manifest, dry_run=True, log=MagicMock())
            self.assertTrue(success)
            self.assertFalse(already_installed)

    @patch("src.core.installer.subprocess.run")
    @patch("src.core.installer.is_app_installed_advanced", return_value=False)
    def test_install_app_winget_success_and_override(self, _mock_inst, mock_subproc):
        """Winget install must pass --override when custom silent_args are provided."""
        mock_subproc.return_value = MagicMock(returncode=0, stdout="Successfully installed", stderr="")
        manifest = {
            "id": "vs_community",
            "name": "Visual Studio Community",
            "install": {
                "type": "winget",
                "winget_id": "Microsoft.VisualStudio.2022.Community",
                "silent_args": "--add Workload --passive",
                "refresh_env_after": False,
            },
        }
        success, already_installed = install_app(manifest, log=MagicMock())
        self.assertTrue(success)
        self.assertFalse(already_installed)
        cmd_called = mock_subproc.call_args[0][0]
        self.assertIn("--override", cmd_called)
        self.assertIn("--add Workload --passive", cmd_called)

    @patch("src.core.installer.subprocess.run")
    @patch("src.core.installer.is_app_installed_advanced", return_value=False)
    def test_install_app_winget_already_installed_and_reboot_codes(self, _mock_inst, mock_subproc):
        """Winget NO_UPGRADE_FOUND, stdout match, and 3010 reboot codes must succeed."""
        manifest = {
            "id": "cura",
            "name": "Cura",
            "install": {"type": "winget", "winget_id": "UltiMaker.Cura", "refresh_env_after": False},
        }

        mock_subproc.return_value = MagicMock(returncode=2316632107, stdout="", stderr="")
        self.assertEqual(install_app(manifest, log=MagicMock()), (True, True))

        mock_subproc.return_value = MagicMock(
            returncode=1, stdout="Found an existing package already installed.", stderr=""
        )
        self.assertEqual(install_app(manifest, log=MagicMock()), (True, True))

        mock_subproc.return_value = MagicMock(returncode=3010, stdout="Reboot required.", stderr="")
        self.assertEqual(install_app(manifest, log=MagicMock()), (True, False))

    @patch("src.core.installer.subprocess.run")
    @patch("src.core.installer.is_app_installed_advanced", return_value=False)
    def test_install_app_cli_managers_choco_scoop_cargo_ptr(self, _mock_inst, mock_subproc):
        """Chocolatey, Scoop, Cargo Binstall, and PTR strategies must invoke their CLIs."""
        mock_subproc.return_value = MagicMock(returncode=0, stdout="OK", stderr="")
        cases = [
            ("choco", "everythingpowertoys", "", "choco"),
            ("scoop", "curl", "", "scoop"),
            ("cargo", "ripgrep", "--version 14.1.0", "cargo-binstall"),
            ("ptr", "ProcessKiller", "--force", "ptr"),
        ]
        for inst_type, pkg_id, args, expected_bin in cases:
            manifest = {
                "id": pkg_id,
                "name": pkg_id,
                "install": {"type": inst_type, "package_id": pkg_id, "args": args, "refresh_env_after": False},
            }
            success, already = install_app(manifest, log=MagicMock())
            self.assertTrue(success)
            self.assertFalse(already)
            self.assertEqual(mock_subproc.call_args[0][0][0], expected_bin)

    @patch("src.core.installer.subprocess.run")
    @patch("src.core.installer.is_app_installed_advanced", return_value=False)
    def test_install_app_local_exe_and_msi_and_failure(self, _mock_inst, mock_subproc):
        """Local EXE and MSI installers must run safely without shell=True."""
        mock_subproc.return_value = MagicMock(returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as tmp:
            exe_path = os.path.join(tmp, "setup.exe")
            msi_path = os.path.join(tmp, "pkg.msi")
            open(exe_path, "wb").close()
            open(msi_path, "wb").close()

            exe_manifest = {
                "id": "exe_app",
                "name": "Exe App",
                "install": {"type": "exe", "local_installer": "setup.exe", "refresh_env_after": False},
            }
            self.assertEqual(install_app(exe_manifest, installers_dir=tmp, log=MagicMock()), (True, False))

            msi_manifest = {
                "id": "msi_app",
                "name": "MSI App",
                "install": {"type": "msi", "local_installer": "pkg.msi", "refresh_env_after": False},
            }
            self.assertEqual(install_app(msi_manifest, installers_dir=tmp, log=MagicMock()), (True, False))
            self.assertEqual(mock_subproc.call_args[0][0][0], "msiexec")

        # Winget failure without fallback must return (False, False)
        mock_subproc.return_value = MagicMock(returncode=1, stdout="Failed", stderr="Err")
        fail_manifest = {
            "id": "fail_app",
            "name": "Fail App",
            "install": {"type": "winget", "winget_id": "Fail.Id", "refresh_env_after": False},
        }
        self.assertEqual(install_app(fail_manifest, log=MagicMock()), (False, False))

    def test_install_app_zip_sandboxed(self):
        """Portable ZIP installation must extract safely inside target_drive/Apps/<id>."""
        with tempfile.TemporaryDirectory() as temp_dir:
            installers_dir = os.path.join(temp_dir, "instaladores")
            os.makedirs(installers_dir, exist_ok=True)
            zip_file = os.path.join(installers_dir, "portable_tool.zip")
            with zipfile.ZipFile(zip_file, "w") as archive:
                archive.writestr("tool.exe", "dummy binary content")

            manifest = {
                "id": "portable_tool",
                "name": "Portable Tool",
                "install": {"type": "zip", "local_installer": "portable_tool.zip", "refresh_env_after": False},
            }
            with patch("src.core.installer.is_app_installed_advanced", return_value=False):
                success, _already = install_app(
                    manifest, installers_dir=installers_dir, target_drive=temp_dir, log=MagicMock()
                )
                self.assertTrue(success)
                self.assertTrue(os.path.exists(os.path.join(temp_dir, "Apps", "portable_tool", "tool.exe")))

    def test_refresh_environment_expands_variables_and_keeps_comspec(self):
        """refresh_environment must expand %SystemRoot% and preserve a valid ComSpec."""
        orig_env = dict(os.environ)
        try:
            refresh_environment(log=MagicMock())
            comspec = os.environ.get("ComSpec", "")
            self.assertTrue(os.path.isabs(comspec))
            self.assertTrue(os.path.exists(comspec))
            self.assertNotIn("%", comspec)
            self.assertNotIn("%SystemRoot%", os.environ.get("PATH", ""))
        finally:
            os.environ.clear()
            os.environ.update(orig_env)

    def test_detection_no_false_positives_for_missing_or_script_apps(self):
        """Missing binaries and script-only manifests must report not installed."""
        dummy = {
            "id": "non_existent_custom_app",
            "name": "Non Existent Custom App",
            "install": {"type": "winget", "winget_id": "NonExistent.999", "check_command": "no_such_bin_xyz"},
        }
        self.assertFalse(is_app_installed_advanced(dummy))
        self.assertFalse(is_app_installed_advanced({"id": "tweaks", "install": {"type": "script"}}))


if __name__ == "__main__":
    unittest.main()
