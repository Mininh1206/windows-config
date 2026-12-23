"""Reverse synchronization of live Windows dotfiles back into the repository.

Scans catalog manifests for declared config.files entries, compares live OS
files against repository templates, and safely copies user-selected updates
from the host system into apps/<category>/<app>/files/.
"""

import filecmp
import json
import os
import shutil
from typing import Dict, List, Optional

from src.core.console import ConsoleWriter, default_console
from src.core.logger import Logger, get_logger
from src.core.paths import resolve_path_vars
from src.core.tui import (
    C_CYAN,
    C_GRAY,
    C_GREEN,
    C_RED,
    C_RESET,
    C_WHITE,
    C_YELLOW,
    clear_screen,
    tui_confirm,
    tui_header,
    tui_multi_checkbox,
)


def scan_syncable_dotfiles(
    apps_base_dir: Optional[str] = None,
    log: Optional[Logger] = None,
) -> List[Dict]:
    """Scan all catalog manifests and inspect live vs repository file status."""
    active_logger = log or get_logger()
    if apps_base_dir is None:
        apps_base_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "apps")
        )

    syncable_items: List[Dict] = []
    if not os.path.exists(apps_base_dir):
        return syncable_items

    # Walk the entire apps/ tree looking for manifest.json descriptors
    for root, _dirs, files in os.walk(apps_base_dir):
        if "manifest.json" not in files:
            continue

        # Load and parse each app manifest defensively
        manifest_path = os.path.join(root, "manifest.json")
        try:
            with open(manifest_path, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            active_logger.warning(
                "Skipping unreadable manifest during dotfile scan",
                path=manifest_path,
                error=str(exc),
            )
            continue

        # Extract declared file deployment rules from the config block
        app_id = manifest.get("id")
        app_name = manifest.get("name", app_id)
        category = manifest.get("category", "utilidades")
        file_rules = manifest.get("config", {}).get("files", [])

        for rule in file_rules:
            source_name = rule.get("source")
            dest_raw = rule.get("destination")
            if not source_name or not dest_raw:
                continue

            # Resolve both repository template path and live OS target path
            repo_file_path = os.path.join(root, "files", source_name)
            system_file_path = resolve_path_vars(dest_raw)
            system_exists = os.path.exists(system_file_path)
            repo_exists = os.path.exists(repo_file_path)

            # Determine whether live content diverges from the repository copy
            is_modified = _is_file_modified(
                system_file_path, repo_file_path, system_exists, repo_exists
            )

            syncable_items.append(
                {
                    "app_id": app_id,
                    "app_name": app_name,
                    "category": category,
                    "source_name": source_name,
                    "dest_raw": dest_raw,
                    "repo_file_path": repo_file_path,
                    "system_file_path": system_file_path,
                    "system_exists": system_exists,
                    "repo_exists": repo_exists,
                    "is_modified": is_modified,
                    "folder_path": root,
                }
            )

    return syncable_items


def _is_file_modified(
    system_path: str,
    repo_path: str,
    system_exists: bool,
    repo_exists: bool,
) -> bool:
    """Return True when the live OS file differs from or is missing in the repo."""
    if system_exists and repo_exists:
        try:
            return not filecmp.cmp(system_path, repo_path, shallow=False)
        except OSError:
            return True
    return system_exists and not repo_exists


def perform_sync(
    items_to_sync: List[Dict],
    dry_run: bool = False,
    log: Optional[Logger] = None,
) -> List[Dict]:
    """Copy selected live OS dotfiles into the repository's files/ directories.

    Safety guarantee: this function only reads from the OS and writes inside
    the repository paths specified in repo_file_path.
    """
    active_logger = log or get_logger()
    results: List[Dict] = []

    # Copy each selected live OS file back into the repository files/ folder
    for item in items_to_sync:
        sys_path = item["system_file_path"]
        repo_path = item["repo_file_path"]
        app_name = item["app_name"]
        file_name = item["source_name"]

        # Skip missing live files rather than aborting the whole batch
        if not os.path.exists(sys_path):
            results.append(
                {
                    "app": app_name,
                    "file": file_name,
                    "status": "ERROR (Not found on system)",
                    "success": False,
                }
            )
            continue

        # Respect dry-run mode by reporting simulated success without writing
        if dry_run:
            results.append(
                {
                    "app": app_name,
                    "file": file_name,
                    "status": "SIMULATED",
                    "success": True,
                }
            )
            continue

        # Ensure parent directory exists and preserve timestamps with copy2
        try:
            os.makedirs(os.path.dirname(repo_path), exist_ok=True)
            shutil.copy2(sys_path, repo_path)
            active_logger.info("Dotfile synced to repository", app=app_name, file=file_name)
            results.append(
                {
                    "app": app_name,
                    "file": file_name,
                    "status": "SYNCED",
                    "success": True,
                }
            )
        except OSError as exc:
            active_logger.error("Failed to sync dotfile", app=app_name, file=file_name, error=str(exc))
            results.append(
                {
                    "app": app_name,
                    "file": file_name,
                    "status": f"ERROR: {exc}",
                    "success": False,
                }
            )

    return results


def interactive_sync_dotfiles(
    apps_base_dir: Optional[str] = None,
    dry_run: bool = False,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Run the interactive TUI workflow for reverse-syncing dotfiles into the repo."""
    out = console or default_console()
    clear_screen()
    tui_header("REVERSE DOTFILE SYNC", "Import live Windows configurations back into the repository")
    out.write(f"  {C_CYAN}Scanning catalog dotfiles on the local system...{C_RESET}")

    all_items = scan_syncable_dotfiles(apps_base_dir)
    available_items = [item for item in all_items if item["system_exists"]]

    if not available_items:
        out.write(f"\n  {C_YELLOW}No active configuration files were detected on this machine.{C_RESET}")
        out.write(f"  {C_GRAY}(Verify that the applications are installed and their paths exist).{C_RESET}\n")
        return

    # Pre-select files whose live content differs from the repository copy
    ui_items = [
        {
            "label": f"{item['app_name']} ({item['source_name']})",
            "detail": item["dest_raw"],
            "id": f"{item['app_id']}_{item['source_name']}",
            "selected": item["is_modified"],
            "raw": item,
        }
        for item in available_items
    ]

    # Display interactive checkbox menu so the user confirms each file
    selected_raw = tui_multi_checkbox(
        "SELECT DOTFILES TO SYNC FROM SYSTEM",
        ui_items,
        subtitle="Press SPACE to toggle files to copy into each app's files/ directory",
    )
    if not selected_raw:
        clear_screen()
        out.write("Synchronization cancelled. No files were modified.")
        return

    # Show a summary of pending overwrites before asking for confirmation
    clear_screen()
    tui_header("CONFIRM REVERSE SYNC", f"{len(selected_raw)} file(s) will be updated in the repository")
    for item in selected_raw:
        out.write(
            f"  {C_GREEN}✓{C_RESET} {C_WHITE}{item['app_name']:<25}{C_RESET} "
            f"{C_GRAY}{item['source_name']}{C_RESET}  <-  {C_CYAN}{item['system_file_path']}{C_RESET}"
        )

    # Require explicit confirmation before overwriting repository templates
    confirmed = tui_confirm(
        "OVERWRITE REPOSITORY TEMPLATES?",
        "Overwrite repository files with the live configurations from this machine?",
        default_yes=True,
    )
    if not confirmed:
        clear_screen()
        out.write("Synchronization cancelled.")
        return

    # Execute the copy operation and render per-file status badges
    results = perform_sync(selected_raw, dry_run=dry_run)
    clear_screen()
    tui_header("REVERSE SYNC SUMMARY", "Live configurations copied to repository")
    for res in results:
        status_color = C_GREEN if res["success"] else C_RED
        out.write(
            f"  {status_color}[ {res['status']:^12} ]{C_RESET} "
            f"{C_WHITE}{res['app']:<24}{C_RESET} | {res['file']}"
        )

    out.write(f"\n{C_GRAY}{'-' * 86}{C_RESET}")
    out.write(f"  {C_GREEN}✓ Repository updated with live system configurations.{C_RESET}\n")
