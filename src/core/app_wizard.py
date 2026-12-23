"""Interactive TUI wizard for registering new applications in the catalog.

Decomposed into focused step helpers (< 75 lines each) using ConsoleWriter
for terminal output and delegating package creation to app_scaffolder.py.
"""

import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from src.core.app_scaffolder import (
    CATEGORIES,
    DEFAULT_CATEGORY_PRIORITIES,
    create_app_package,
    get_existing_apps,
)
from src.core.console import ConsoleWriter, default_console
from src.core.locations import load_locations
from src.core.multi_search import search_all_repositories
from src.core.tui import (
    C_BOLD, C_CYAN, C_GRAY, C_GREEN, C_MAGENTA, C_RED, C_RESET, C_WHITE, C_YELLOW,
    clear_screen, read_key, tui_confirm, tui_header, tui_input_box,
    tui_multi_checkbox, tui_radio_select, tui_select_menu,
)


def _prompt_package_source(
    query: str,
    existing_apps: List[Dict],
    installers_dir: str,
    out: ConsoleWriter,
) -> Optional[Tuple[str, str, Optional[str], Optional[str], str]]:
    """Search repositories or configure a manual local installer."""
    clear_screen(console=out)
    tui_header("MULTI-REPOSITORY SEARCH", f"Querying catalogs for '{query}'...", console=out)
    out.write(f"  {C_CYAN}Searching Winget, Chocolatey, and Scoop... Please wait.{C_RESET}")

    # Query all configured package managers and highlight already-registered matches
    search_results = search_all_repositories(query)
    menu_options = []
    for item in search_results[:15]:
        item_id = item["id"]
        # Match by normalized package ID or display name against existing catalog
        match = next(
            (
                x
                for x in existing_apps
                if x["id"] == item_id.lower().replace(".", "_")
                or x.get("id") == item["name"].lower().replace(" ", "_")
            ),
            None,
        )
        tag = f" {C_YELLOW}[REGISTERED: {match['category']}/{match['id']}]{C_RESET}" if match else ""
        menu_options.append(
            {
                "label": item["name"][:36],
                "badge": item["source"],
                "detail": f"ID: {item['id']} (v{item['version']}){tag}",
                "value": item,
            }
        )

    selected = tui_select_menu(
        "SELECT PACKAGE OR INSTALL SOURCE",
        menu_options,
        subtitle=f"Matches for '{query}' ordered by priority (Winget > Choco > Scoop)",
        allow_custom=True,
        custom_label="[ M ] Manual Installer / Local File (.exe, .msi, .zip)",
        console=out,
    )
    if not selected:
        return None

    if selected["value"] != "custom_local":
        item = selected["value"]
        return item["name"], item["source"], item["id"], None, ""

    return _prompt_manual_installer(query, installers_dir, out)


def _prompt_manual_installer(
    query: str,
    installers_dir: str,
    out: ConsoleWriter,
) -> Tuple[str, str, Optional[str], str, str]:
    """Configure a local EXE, MSI, ZIP, or portable binary installer."""
    filepath = tui_input_box(
        "LOCAL INSTALLER CONFIGURATION",
        "Enter the local file path (.exe, .msi, .zip) or filename:",
        subtitle="Existing files can be copied automatically to installers/",
        console=out,
    ).strip('"')

    # If the user provided an existing local file, infer type and optionally copy it
    if filepath and os.path.exists(filepath):
        filename = os.path.basename(filepath)
        ext = os.path.splitext(filename)[1].lower().replace(".", "")
        install_type = ext if ext in ("exe", "msi", "zip") else "portable"
        dest = os.path.join(installers_dir, filename)
        # Offer to store a copy in installers/ for reproducible offline setups
        if not os.path.exists(dest) and tui_confirm(
            "COPY LOCAL INSTALLER",
            f"Copy '{filename}' into '{installers_dir}'?",
            default_yes=True,
            console=out,
        ):
            shutil.copy2(filepath, dest)
        local_name = filename
    else:
        # Ask for manual format when the file is not yet present on disk
        type_opts = [
            {"label": "Executable Binary (.exe)", "badge": "EXE", "value": "exe"},
            {"label": "Windows Installer Package (.msi)", "badge": "MSI", "value": "msi"},
            {"label": "Portable ZIP Archive (.zip)", "badge": "ZIP", "value": "zip"},
            {"label": "Standalone Portable Binary", "badge": "BIN", "value": "portable"},
        ]
        sel_type = tui_select_menu("MANUAL INSTALLER FORMAT", type_opts, console=out)
        install_type = sel_type["value"] if sel_type else "exe"
        local_name = filepath or f"{query.lower()}_installer.{install_type}"

    # Suggest standard silent switches for EXE and MSI installers
    silent_args = ""
    if install_type in ("exe", "msi"):
        default_silent = "/VERYSILENT /NORESTART" if install_type == "exe" else "/qb /norestart"
        silent_args = tui_input_box(
            "SILENT INSTALL ARGUMENTS",
            "Unattended command-line switches:",
            default_val=default_silent,
            console=out,
        )
    return query, install_type, None, local_name, silent_args


def _resolve_unique_app_id(
    app_name: str,
    pkg_id: Optional[str],
    existing_apps: List[Dict],
    out: ConsoleWriter,
) -> Optional[str]:
    """Generate a normalized ID and handle duplicate-app confirmation."""
    # Normalize display name into a snake_case folder and manifest identifier
    app_id = app_name.lower().split(" (")[0].replace(" ", "_").replace("-", "_").replace(".", "_")
    # Check whether another package already owns this ID
    existing = next(
        (
            x
            for x in existing_apps
            if x["id"] == app_id or (pkg_id and x.get("id") == pkg_id.lower().replace(".", "_"))
        ),
        None,
    )
    if not existing:
        return app_id

    # Ask for confirmation before overwriting an existing catalog package
    clear_screen(console=out)
    want_overwrite = tui_confirm(
        "APPLICATION ALREADY REGISTERED",
        f"'{existing['name']}' (ID: '{existing['id']}') already exists in "
        f"apps/{existing['category']}/{existing['id']}. Overwrite it?",
        default_yes=True,
        console=out,
    )
    if want_overwrite:
        return app_id

    # Offer to register with a distinct suffix when user declines overwrite
    if tui_confirm("USE ALTERNATIVE ID", "Register under a different unique ID?", default_yes=True, console=out):
        return tui_input_box("ALTERNATIVE ID", "Enter the new lowercase unique ID:", default_val=f"{app_id}_alt", console=out)
    return None


def _prompt_direct_config(
    app_name: str,
    out: ConsoleWriter,
) -> Tuple[bool, List[Dict], Dict[str, str], List[str]]:
    """Collect optional dotfiles and post-install PowerShell commands."""
    has_cfg = tui_confirm(
        "POST-INSTALL CONFIGURATION",
        f"Add dotfiles, configuration scripts, or environment variables for {app_name}?",
        default_yes=False,
        console=out,
    )
    config_files: List[Dict] = []
    imported_map: Dict[str, str] = {}
    config_cmds: List[str] = []
    if not has_cfg:
        return False, config_files, imported_map, config_cmds

    # Collect local dotfiles to import into files/
    want_files = tui_confirm("IMPORT DOTFILES", "Import an existing configuration file from this PC?", default_yes=False, console=out)
    while want_files:
        src_file = tui_input_box("FILE PATH TO IMPORT", "Full path to the file on disk:", console=out).strip('"')
        if src_file and os.path.exists(src_file):
            filename = os.path.basename(src_file)
            dest_path = tui_input_box("TARGET DEPLOY PATH", "Deployment path after reinstall:", default_val=f"$HOME/{filename}", console=out)
            imported_map[src_file] = filename
            config_files.append({"source": filename, "destination": dest_path, "create_backup": True})
        else:
            clear_screen(console=out)
            out.write(f"Warning: file '{src_file}' does not exist.")
        want_files = tui_confirm("IMPORT ANOTHER FILE", "Import another configuration file?", default_yes=False, console=out)

    # Collect optional post-install PowerShell commands
    want_cmds = tui_confirm("POST-INSTALL COMMANDS", "Run PowerShell commands after installation?", default_yes=False, console=out)
    while want_cmds:
        cmd_in = tui_input_box("POWERSHELL COMMAND", "Enter the command to run:", console=out)
        if cmd_in:
            config_cmds.append(cmd_in)
        want_cmds = tui_confirm("ANOTHER COMMAND", "Add another post-install command?", default_yes=False, console=out)

    return True, config_files, imported_map, config_cmds


def interactive_create_app(
    apps_base_dir: Optional[str] = None,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Run the full step-by-step TUI wizard to register a new application."""
    out = console or default_console()
    if apps_base_dir is None:
        apps_base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "apps"))

    installers_dir = os.path.join(os.path.abspath(os.path.join(apps_base_dir, "..")), "instaladores")
    os.makedirs(installers_dir, exist_ok=True)

    # Step 1: Search repositories or select manual local installer
    query = tui_input_box(
        "APPLICATION REGISTRATION WIZARD",
        "Enter the application name or search keyword:",
        subtitle="Automatically searches Winget, Chocolatey, Scoop, or local installers",
        console=out,
    )
    if not query:
        clear_screen(console=out)
        out.write("Operation cancelled.")
        return

    existing_apps = get_existing_apps(apps_base_dir)
    source_info = _prompt_package_source(query, existing_apps, installers_dir, out)
    if not source_info:
        clear_screen(console=out)
        out.write("Operation cancelled.")
        return

    app_name, install_type, selected_pkg_id, local_name, silent_args = source_info
    app_id = _resolve_unique_app_id(app_name, selected_pkg_id, existing_apps, out)
    if not app_id:
        clear_screen(console=out)
        out.write("Operation cancelled.")
        return

    # Step 2: Category, priority, target drive, and DAG dependencies
    cat_opts = [
        {"label": label, "badge": key.upper(), "detail": f"[Priority P{DEFAULT_CATEGORY_PRIORITIES.get(key, 3)}]", "value": key}
        for key, label in CATEGORIES
    ]
    sel_cat = tui_radio_select("SOFTWARE CATEGORY", cat_opts, default_value="utilidades", console=out)
    category = sel_cat["value"] if sel_cat else "utilidades"

    suggested_prio = DEFAULT_CATEGORY_PRIORITIES.get(category, 3)
    prio_opts = [
        {"label": "Phase 0: Shell, Terminal & Base Managers", "badge": "P0", "value": 0},
        {"label": "Phase 1: Languages, SDKs & Runtimes", "badge": "P1", "value": 1},
        {"label": "Phase 2: IDEs, Dev Tools & DevOps", "badge": "P2", "value": 2},
        {"label": "Phase 3: User Applications & Utilities", "badge": "P3", "value": 3},
    ]
    sel_prio = tui_radio_select("INSTALLATION PRIORITY PHASE", prio_opts, default_value=suggested_prio, console=out)
    priority = sel_prio["value"] if sel_prio else suggested_prio

    loc_opts = [
        {"label": loc.get("name", loc["id"]), "badge": loc["id"].upper(), "detail": loc.get("description", ""), "value": loc["id"]}
        for loc in load_locations()
    ]
    default_loc = "games" if category == "juegos" else ("data" if category == "agil" else "apps")
    sel_loc = tui_radio_select("TARGET STORAGE LOCATION", loc_opts, default_value=default_loc, console=out)
    target_location = sel_loc["value"] if sel_loc else default_loc

    dep_items = [
        {"label": ex["name"], "detail": f"ID: {ex['id']} | Cat: {ex['category']}", "id": ex["id"], "selected": False}
        for ex in existing_apps
        if ex["id"] != app_id
    ]
    depends_on = [d["id"] for d in tui_multi_checkbox("PREREQUISITE DEPENDENCIES (DAG)", dep_items, console=out)] if dep_items else []
    check_cmd = tui_input_box("STATUS CHECK COMMAND", "Executable name on PATH to verify installation:", default_val=app_id, console=out)
    has_cfg, cfg_files, imported_map, cfg_cmds = _prompt_direct_config(app_name, out)

    # Step 3: Scaffold package and run unit-test verification
    out_dir = create_app_package(
        app_id=app_id, name=app_name, category=category, install_type=install_type,
        package_id=selected_pkg_id, local_installer=local_name, silent_args=silent_args,
        check_command=check_cmd, priority=priority, depends_on=depends_on,
        target_location=target_location, has_direct_config=has_cfg, config_files=cfg_files,
        config_commands=cfg_cmds, imported_files_map=imported_map, apps_base_dir=apps_base_dir,
    )
    _show_creation_summary(app_name, app_id, category, target_location, install_type, selected_pkg_id or local_name, priority, depends_on, out_dir, out)


def _show_creation_summary(
    app_name: str,
    app_id: str,
    category: str,
    target_location: str,
    install_type: str,
    source_ref: Optional[str],
    priority: int,
    depends_on: List[str],
    out_dir: str,
    out: ConsoleWriter,
) -> None:
    """Display final creation summary card and run the unit test suite."""
    # Render key metadata fields for the newly registered package
    clear_screen(console=out)
    tui_header("APPLICATION REGISTERED SUCCESSFULLY", f"Modular package created in '{category}/{app_id}'", console=out)
    out.write(f"  {C_CYAN}Display Name    :{C_RESET} {C_BOLD}{app_name}{C_RESET}")
    out.write(f"  {C_CYAN}Unique ID       :{C_RESET} {C_WHITE}{app_id}{C_RESET}")
    out.write(f"  {C_CYAN}Category        :{C_RESET} {C_WHITE}{category}{C_RESET}")
    out.write(f"  {C_CYAN}Target Drive    :{C_RESET} {C_YELLOW}{target_location.upper()}{C_RESET}")
    out.write(f"  {C_CYAN}Install Type    :{C_RESET} {C_GREEN}{install_type.upper()}{C_RESET} {C_GRAY}({source_ref}){C_RESET}")
    out.write(f"  {C_CYAN}Priority Phase  :{C_RESET} {C_MAGENTA}Phase {priority}{C_RESET}")
    if depends_on:
        out.write(f"  {C_CYAN}DAG Dependencies:{C_RESET} {C_YELLOW}{', '.join(depends_on)}{C_RESET}")
    out.write(f"  {C_CYAN}Directory       :{C_RESET} {C_GRAY}{out_dir}{C_RESET}\n")

    # Execute the automated unit-test suite to validate schema and integrity
    out.write(f"  {C_YELLOW}Running TDD validation suite...{C_RESET}")
    test_proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], capture_output=True, text=True)
    # Report pass/fail outcome before returning to the parent menu
    if test_proc.returncode == 0:
        out.write(f"  {C_GREEN}{C_BOLD}✓ Validation passed:{C_RESET} manifest, paths, and dependencies are valid.")
    else:
        out.write(f"  {C_RED}Test warnings detected:{C_RESET}")
        out.write(test_proc.stderr or test_proc.stdout)

    out.write(f"\n{C_GRAY}{'─' * 86}{C_RESET}")
    out.write(f"  {C_WHITE}Press any key to return to console...{C_RESET}")
    read_key()
    clear_screen(console=out)
