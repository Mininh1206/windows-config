"""Strategy implementations for each supported Windows package installer type.

Encapsulates Winget, Chocolatey, Scoop, Cargo Binstall, PTR, and local
EXE/MSI/ZIP installation logic behind uniform strategy callables so adding a
new package manager never requires modifying the core orchestrator (OCP).
"""

import os
import subprocess
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

from src.core.logger import Logger
from src.core.paths import safe_join_within

# Generous timeout for large SDK/IDE installers (30 minutes)
INSTALL_TIMEOUT_SEC = 1800

# Winget exit codes indicating the package is already installed / up to date
_WINGET_ALREADY_INSTALLED_CODES = {2316632107, 2316632109, -1978335189, -1978335187}
_WINGET_SUCCESS_CODES = {0, 3010, 1641}
_GENERIC_SILENT_SWITCHES = {
    "/s",
    "/verysilent",
    "/quiet",
    "/silent",
    "--silent",
    "--quiet",
    "/qn",
    "/qb",
    "-s",
}


def run_winget_strategy(
    app_name: str,
    package_id: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Install a package via Winget. Returns (success, already_installed) or None to fallback."""
    log.info("Installing via Winget", app=app_name, package_id=package_id)
    notify("Installing via Winget...")

    cmd = [
        "winget",
        "install",
        "--id",
        package_id,
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
    ]
    clean_args = args.strip()
    if clean_args and clean_args.lower() not in _GENERIC_SILENT_SWITCHES:
        cmd.extend(["--override", clean_args])

    res = runner(cmd, capture_output=True, text=True, errors="ignore", timeout=INSTALL_TIMEOUT_SEC)
    log.log_raw(res.stdout)
    log.log_raw(res.stderr)

    stdout_lower = (res.stdout or "").lower()
    if res.returncode in _WINGET_SUCCESS_CODES:
        log.log("Winget installation completed", "SUCCESS", app=app_name, returncode=res.returncode)
        return True, False

    if (
        res.returncode in _WINGET_ALREADY_INSTALLED_CODES
        or "found an existing package already installed" in stdout_lower
        or "no available upgrade found" in stdout_lower
    ):
        log.info("Application already installed and up to date via Winget", app=app_name)
        notify("Already installed and up to date.")
        return True, True

    log.warning("Winget exited with error; checking fallback", app=app_name, returncode=res.returncode)
    return None


def _run_cli_manager(
    manager_label: str,
    base_cmd: List[str],
    app_name: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Shared helper for CLI package managers (Chocolatey, Scoop, Cargo, PTR)."""
    log.info(f"Installing via {manager_label}", app=app_name, command=" ".join(base_cmd))
    notify(f"Installing via {manager_label}...")

    cmd = list(base_cmd)
    if args and args.strip():
        cmd.extend(args.strip().split())

    res = runner(cmd, capture_output=True, text=True, errors="ignore", timeout=INSTALL_TIMEOUT_SEC)
    log.log_raw(res.stdout)
    log.log_raw(res.stderr)

    if res.returncode == 0:
        log.log(f"{manager_label} installation completed", "SUCCESS", app=app_name)
        return True, False

    log.warning(f"{manager_label} exited with error", app=app_name, returncode=res.returncode)
    return None


def run_choco_strategy(
    app_name: str,
    package_id: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Install a package via Chocolatey."""
    return _run_cli_manager(
        "Chocolatey", ["choco", "install", package_id, "-y", "--no-progress"], app_name, args, notify, log, runner
    )


def run_scoop_strategy(
    app_name: str,
    package_id: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Install a package via Scoop."""
    return _run_cli_manager("Scoop", ["scoop", "install", package_id], app_name, args, notify, log, runner)


def run_cargo_strategy(
    app_name: str,
    package_id: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Install a Rust binary via cargo-binstall."""
    return _run_cli_manager(
        "Cargo Binstall", ["cargo-binstall", "--no-confirm", package_id], app_name, args, notify, log, runner
    )


def run_ptr_strategy(
    app_name: str,
    package_id: str,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Optional[Tuple[bool, bool]]:
    """Install a PowerToys Run plugin via ptr."""
    return _run_cli_manager("PTR", ["ptr", "add", package_id], app_name, args, notify, log, runner)


# Registry mapping manifest install.type to its package-manager strategy
PACKAGE_MANAGER_STRATEGIES: Dict[str, Callable] = {
    "winget": run_winget_strategy,
    "choco": run_choco_strategy,
    "scoop": run_scoop_strategy,
    "cargo": run_cargo_strategy,
    "ptr": run_ptr_strategy,
}


def _extract_zip_safely(local_path: str, target_dir: str) -> None:
    """Extract a ZIP archive while guarding every member against Zip-Slip traversal."""
    os.makedirs(target_dir, exist_ok=True)
    with zipfile.ZipFile(local_path, "r") as archive:
        for member in archive.namelist():
            # Validate every archive entry stays strictly inside target_dir
            safe_join_within(target_dir, member)
        archive.extractall(target_dir)


def run_local_installer_strategy(
    install_type: str,
    local_installer: str,
    installers_dir: str,
    target_drive: str,
    manifest: Dict,
    args: str,
    notify: Callable[[str], None],
    log: Logger,
    runner: Callable = subprocess.run,
) -> Tuple[bool, bool]:
    """Execute a local EXE, MSI, or ZIP installer located inside installers_dir."""
    app_name = manifest.get("name", manifest.get("id", "Unknown"))
    try:
        local_path = safe_join_within(installers_dir, local_installer)
    except ValueError as exc:
        log.error("Blocked unsafe local installer path", installer=local_installer, error=str(exc))
        return False, False

    if not os.path.exists(local_path):
        log.error("Local installer not found", path=local_path)
        return False, False

    # 1. Local EXE installer
    if install_type == "exe" or (install_type == "winget" and local_installer.lower().endswith(".exe")):
        log.info("Running local EXE installer", app=app_name, installer=local_installer)
        notify(f"Running {local_installer}...")
        switches = args.strip().split() if args and args.strip() else ["/S", "/silent", "/quiet"]
        res = runner([local_path, *switches], capture_output=True, text=True, errors="ignore", timeout=INSTALL_TIMEOUT_SEC)
        log.log_raw(res.stdout)
        log.log_raw(res.stderr)
        return res.returncode == 0, False

    # 2. Local MSI package via msiexec
    if install_type == "msi" or (install_type == "winget" and local_installer.lower().endswith(".msi")):
        log.info("Running local MSI installer", app=app_name, installer=local_installer)
        notify(f"Installing MSI {local_installer}...")
        res = runner(
            ["msiexec", "/i", local_path, "/qb", "/norestart"],
            capture_output=True,
            text=True,
            errors="ignore",
            timeout=INSTALL_TIMEOUT_SEC,
        )
        log.log_raw(res.stdout)
        log.log_raw(res.stderr)
        return res.returncode == 0, False

    # 3. Portable ZIP archive with Zip-Slip protection
    if install_type == "zip":
        log.info("Extracting portable ZIP archive", app=app_name, archive=local_installer)
        notify("Extracting portable archive...")
        target_apps_dir = os.path.join(f"{target_drive}\\", "Apps", manifest.get("id", app_name))
        try:
            _extract_zip_safely(local_path, target_apps_dir)
            log.log("ZIP extraction completed", "SUCCESS", app=app_name, target=target_apps_dir)
            return True, False
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            log.error("ZIP extraction failed", app=app_name, error=str(exc))
            return False, False

    return False, False
