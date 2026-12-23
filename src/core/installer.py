"""Application installation orchestrator delegating to modular strategies.

Coordinates presence detection (detector.py), package-manager or local-binary
strategies (installer_strategies.py), and post-install environment refreshes
(environment.py) while maintaining full backward compatibility.
"""

import subprocess
from typing import Callable, Dict, Optional, Tuple

from src.core.detector import (
    check_registry_uninstall,
    check_standard_paths,
    check_winget_list,
    is_app_installed_advanced,
)
from src.core.environment import refresh_environment
from src.core.installer_strategies import (
    PACKAGE_MANAGER_STRATEGIES,
    run_local_installer_strategy,
)
from src.core.logger import Logger, get_logger
from src.core.paths import resolve_path_vars as resolve_env_path

# Re-export detection and environment helpers for backward compatibility
__all__ = [
    "resolve_env_path",
    "check_registry_uninstall",
    "check_standard_paths",
    "check_winget_list",
    "is_app_installed_advanced",
    "refresh_environment",
    "install_app",
]


def _extract_package_id(manifest: Dict, install_meta: Dict) -> Optional[str]:
    """Resolve the canonical package or installer identifier from manifest fields."""
    return (
        install_meta.get("package_id")
        or install_meta.get("winget_id")
        or install_meta.get("choco_id")
        or install_meta.get("scoop_id")
        or install_meta.get("local_installer")
        or manifest.get("winget_id")
    )


def install_app(
    manifest: Dict,
    installers_dir: str = "",
    target_drive: str = "C:",
    dry_run: bool = False,
    progress_callback: Optional[Callable[[str], None]] = None,
    log: Optional[Logger] = None,
) -> Tuple[bool, bool]:
    """Install an application using its declared strategy. Returns (success, already_installed)."""
    active_logger = log or get_logger()
    app_id = manifest.get("id", "")
    app_name = manifest.get("name", app_id)
    install_meta = manifest.get("install", {})
    install_type = install_meta.get("type", "winget").lower()
    package_id = _extract_package_id(manifest, install_meta)
    args = install_meta.get("args") or install_meta.get("silent_args") or ""
    should_refresh_env = install_meta.get("refresh_env_after", True)

    def _notify(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    try:
        # 1. Script/manual apps delegate all work to their configuration hook
        if install_type in ("script", "none", "manual"):
            active_logger.info("Application managed by configuration hook", app=app_name)
            _notify("Managed by configuration script...")
            return True, False

        # 2. Skip installation if the application is already present on the system
        _notify("Checking system presence...")
        if is_app_installed_advanced(manifest):
            active_logger.info("Application already installed", app=app_name)
            _notify("Already installed.")
            return True, True

        # 3. Short-circuit cleanly in dry-run simulation mode
        if dry_run:
            active_logger.info(
                "Simulated installation",
                app=app_name,
                install_type=install_type,
                package_id=package_id,
            )
            _notify("Simulating installation...")
            return True, False

        # 4. Dispatch to the registered package-manager strategy if applicable
        strategy = PACKAGE_MANAGER_STRATEGIES.get(install_type)
        if strategy and package_id:
            outcome = strategy(app_name, package_id, args, _notify, active_logger, subprocess.run)
            if outcome is not None:
                success, already_installed = outcome
                if success and not already_installed and should_refresh_env:
                    _notify("Refreshing environment variables...")
                    refresh_environment(log=active_logger)
                return success, already_installed

        # 5. Execute local EXE/MSI/ZIP installer (primary or fallback)
        local_installer = (
            package_id
            if install_type in ("exe", "msi", "zip")
            else install_meta.get("local_installer")
        )
        if local_installer and installers_dir:
            success, already_installed = run_local_installer_strategy(
                install_type,
                local_installer,
                installers_dir,
                target_drive,
                manifest,
                args,
                _notify,
                active_logger,
                subprocess.run,
            )
            if success and should_refresh_env:
                _notify("Refreshing environment variables...")
                refresh_environment(log=active_logger)
            return success, already_installed

        active_logger.error("Installation failed: no valid strategy succeeded", app=app_name)
        return False, False
    except Exception as exc:
        active_logger.error("Unexpected error installing application", app=app_name, error=str(exc))
        return False, False
