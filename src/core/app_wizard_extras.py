"""Interactive TUI wizards for managing drive locations and registering extras.

Separated from app_wizard.py to keep each wizard module cohesive and under the
SRP file-length threshold.
"""

import os
from typing import Optional

from src.core.app_scaffolder import create_app_package, get_existing_apps
from src.core.console import ConsoleWriter, default_console
from src.core.locations import add_custom_location, load_locations
from src.core.tui import (
    C_BOLD,
    C_CYAN,
    C_GRAY,
    C_GREEN,
    C_RED,
    C_RESET,
    C_WHITE,
    C_YELLOW,
    clear_screen,
    read_key,
    tui_confirm,
    tui_header,
    tui_input_box,
    tui_select_menu,
)


def _prompt_add_location(out: ConsoleWriter) -> None:
    """Collect fields for a new custom storage pool and persist to locations.json."""
    clear_screen(console=out)
    tui_header("NEW STORAGE LOCATION", "Define a new drive target and environment variable", console=out)

    # Collect unique identifier and metadata for the new drive pool
    loc_id = tui_input_box("LOCATION ID", "Lowercase unique ID (e.g. vms, models, backups):", default_val="vms", console=out).strip().lower()
    if not loc_id:
        return

    name = tui_input_box("DISPLAY NAME", "Descriptive label:", default_val=f"{loc_id.capitalize()} Drive", console=out)
    description = tui_input_box("DESCRIPTION", "Content description:", default_val=f"Files and data for {loc_id}", console=out)
    env_var = tui_input_box("ENVIRONMENT VARIABLE", "Env var name to export:", default_val=f"DRIVE_{loc_id.upper()}", console=out).upper()
    pref_drv = tui_input_box("PREFERRED DRIVE", "Default drive letter (e.g. D:, E:, C:):", default_val="C:", console=out).upper()
    subpath = tui_input_box("DEFAULT SUBFOLDER", "Optional subfolder on target drive:", default_val=loc_id.capitalize(), console=out)

    # Persist the new location entry to config/locations.json
    success = add_custom_location(
        loc_id=loc_id, name=name, description=description, env_var=env_var,
        preferred_drive=pref_drv, fallback_drive="C:", target_subpath=subpath,
    )
    clear_screen(console=out)
    if success:
        out.write(f"{C_GREEN}{C_BOLD}✓ Location '{name}' [{loc_id.upper()}] saved to config/locations.json.{C_RESET}\n")
        out.write(f"  {C_CYAN}Exported variable:{C_RESET} {C_WHITE}${env_var}{C_RESET}")
        out.write(f"  {C_CYAN}Preferred drive  :{C_RESET} {C_WHITE}{pref_drv}{C_RESET}")
        out.write(f"\n{C_GRAY}Press any key to continue...{C_RESET}")
    else:
        out.write(f"{C_RED}Failed to save storage location.{C_RESET}")
    read_key()


def interactive_manage_locations(console: Optional[ConsoleWriter] = None) -> None:
    """Interactive TUI menu for inspecting and adding storage drive locations."""
    out = console or default_console()
    # Loop until the user cancels out of the locations menu
    while True:
        locations = load_locations()
        # Build menu items from currently configured storage pools
        options = [
            {
                "label": loc.get("name", loc["id"]),
                "badge": loc["id"].upper(),
                "detail": f"[{loc.get('env_var', '')}] Pref: {loc.get('preferred_drive', 'C:')} | {loc.get('description', '')}",
                "value": loc["id"],
            }
            for loc in locations
        ]
        options.append(
            {
                "label": "+ Add New Storage Location",
                "badge": "NEW",
                "detail": "Register a new drive destination (e.g. vms, models, backups)",
                "value": "__add_new__",
            }
        )

        sel = tui_select_menu(
            "MODULAR STORAGE LOCATIONS MANAGER",
            options,
            subtitle="Select a location to inspect or add a new one (ESC to exit)",
            console=out,
        )
        if not sel:
            break

        if sel["value"] == "__add_new__":
            _prompt_add_location(out)
            continue

        # Show detailed breakdown for the selected location
        loc = next((item for item in locations if item["id"] == sel["value"]), None)
        if loc:
            clear_screen(console=out)
            tui_header(f"LOCATION DETAILS: {loc.get('name', loc['id']).upper()}", f"ID: {loc['id']}", console=out)
            out.write(f"  {C_CYAN}Name          :{C_RESET} {C_WHITE}{loc.get('name', '')}{C_RESET}")
            out.write(f"  {C_CYAN}Description   :{C_RESET} {C_GRAY}{loc.get('description', '')}{C_RESET}")
            out.write(f"  {C_CYAN}Env Variable  :{C_RESET} {C_YELLOW}${loc.get('env_var', '')}{C_RESET}")
            out.write(f"  {C_CYAN}Preferred Drv :{C_RESET} {C_GREEN}{loc.get('preferred_drive', 'C:')}{C_RESET}")
            out.write(f"  {C_CYAN}Subfolder     :{C_RESET} {C_WHITE}{loc.get('target_subpath', '')}{C_RESET}")
            out.write(f"\n{C_GRAY}Press any key to return...{C_RESET}")
            read_key()


def interactive_create_extra(
    apps_base_dir: Optional[str] = None,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Interactive TUI wizard to register a modular extra under an existing parent app."""
    out = console or default_console()
    if apps_base_dir is None:
        apps_base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "apps"))

    # Filter out nested extras so only top-level parent apps can be selected
    existing = get_existing_apps(apps_base_dir)
    parent_apps = [
        app for app in existing
        if "\\extras\\" not in app["folder_path"] and "/extras/" not in app["folder_path"]
    ]
    if not parent_apps:
        clear_screen(console=out)
        tui_header("ADD EXTRA TO APPLICATION", "No parent applications found in catalog", console=out)
        out.write(f"  {C_RED}Register at least one parent application first.{C_RESET}\n")
        out.write("  Press any key to continue...")
        read_key()
        return

    # Present sorted parent apps so the user picks the extra's owner
    options = [
        {"label": app["name"][:36], "badge": app.get("category", "app").upper(), "detail": f"ID: {app['id']}", "value": app}
        for app in sorted(parent_apps, key=lambda x: (x.get("category", ""), x.get("name", "")))
    ]
    sel_parent = tui_select_menu(
        "SELECT PARENT APPLICATION",
        options,
        subtitle="Choose the parent app that will own this modular extra",
        console=out,
    )
    if not sel_parent:
        clear_screen(console=out)
        return

    # Extract parent identity and category for scaffolding under extras/
    parent_app = sel_parent["value"]
    parent_id = parent_app["id"]
    category = parent_app.get("category", "utilidades")

    # Collect extra identity, install strategy, and direct-config preference
    extra_name = tui_input_box(f"NEW EXTRA FOR {parent_app['name'].upper()}", "Display name for this extra/plugin:", console=out)
    if not extra_name:
        clear_screen(console=out)
        return

    extra_id = tui_input_box(
        "UNIQUE EXTRA ID",
        "Lowercase ID without spaces:",
        default_val=extra_name.lower().replace(" ", "_").replace("-", "_"),
        console=out,
    ).strip().lower()

    type_options = [
        {"label": "PowerShell Hook / Script", "badge": "SCRIPT", "value": "script"},
        {"label": "PowerToys Run Plugin (ptr)", "badge": "PTR", "value": "ptr"},
        {"label": "Chocolatey Package", "badge": "CHOCO", "value": "choco"},
        {"label": "Cargo Binary (cargo-binstall)", "badge": "CARGO", "value": "cargo"},
        {"label": "Official Winget Package", "badge": "WINGET", "value": "winget"},
        {"label": "Portable ZIP Archive", "badge": "ZIP", "value": "zip"},
        {"label": "Config Only (Dotfiles / Hook)", "badge": "CONFIG", "value": "none"},
    ]
    sel_type = tui_select_menu("EXTRA INSTALL METHOD", type_options, console=out)
    install_type = sel_type["value"] if sel_type else "script"
    package_id = (
        tui_input_box("PACKAGE / PLUGIN ID", f"Enter identifier for {install_type.upper()}:", console=out)
        if install_type in ("winget", "choco", "scoop", "cargo", "ptr")
        else None
    )
    has_cfg = tui_confirm("DIRECT CONFIGURATION", "Include config files or a configure.ps1 hook?", console=out)

    # Scaffold the extra under apps/<category>/<parent_id>/extras/<extra_id>/
    app_dir = create_app_package(
        app_id=extra_id, name=extra_name, category=category, install_type=install_type,
        package_id=package_id, priority=3, depends_on=[], has_direct_config=has_cfg,
        is_extra=True, parent_app_id=parent_id, apps_base_dir=apps_base_dir,
    )
    clear_screen(console=out)
    tui_header("EXTRA REGISTERED SUCCESSFULLY", f"Location: apps/{category}/{parent_id}/extras/{extra_id}", console=out)
    out.write(f"  {C_GREEN}{C_BOLD}✓ Extra '{extra_name}' [{extra_id}] registered under '{parent_app['name']}'.{C_RESET}\n")
    out.write(f"  {C_CYAN}Directory:{C_RESET} {C_WHITE}{app_dir}{C_RESET}")
    out.write(f"\n{C_GRAY}Press any key to continue...{C_RESET}")
    read_key()
