"""Windows 11 Configurator — Interactive Application & Dotfile Builder CLI.

Provides a TUI hub for registering new apps, adding modular extras, managing
multi-drive storage locations, or reverse-syncing live OS dotfiles.
"""

import argparse
import os
import sys
from typing import List, Optional

# Ensure project root is importable when invoked directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.app_builder import (
    interactive_create_app,
    interactive_create_extra,
    interactive_manage_locations,
)
from src.core.console import ConsoleWriter, default_console
from src.core.sync_dotfiles import interactive_sync_dotfiles
from src.core.tui import clear_screen, tui_select_menu


def main(
    argv: Optional[List[str]] = None,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Parse CLI flags and dispatch to the selected interactive builder workflow."""
    out = console or default_console()
    parser = argparse.ArgumentParser(description="Windows 11 Configurator - Application Builder")
    parser.add_argument(
        "--sync-from-system",
        "-s",
        action="store_true",
        help="Reverse-sync live OS dotfiles back into the repository's files/ folders",
    )
    args = parser.parse_args(argv)

    # Fast path: jump directly to reverse dotfile sync when requested via CLI
    if args.sync_from_system:
        interactive_sync_dotfiles(console=out)
        return

    # Otherwise display the interactive Builder main menu
    options = [
        {
            "label": "Register / Add New Application",
            "badge": "NEW",
            "detail": "Search package managers or configure a local installer",
            "value": "create",
        },
        {
            "label": "Add Extra / Plugin to Existing App",
            "badge": "EXTRA",
            "detail": "Create a 1-level modular extra under a parent app",
            "value": "extra",
        },
        {
            "label": "Manage Storage Locations & Drives",
            "badge": "DRIVES",
            "detail": "Configure multi-drive pools (Apps, Games, Data, etc.)",
            "value": "locations",
        },
        {
            "label": "Reverse-Sync Dotfiles from System",
            "badge": "SYNC",
            "detail": "Copy live Windows configuration files back into the repo",
            "value": "sync",
        },
    ]
    selected = tui_select_menu(
        "APPLICATION & CONFIGURATION BUILDER",
        options,
        subtitle="Select an action to perform",
        allow_custom=False,
        console=out,
    )
    if not selected:
        clear_screen(console=out)
        return

    # Dispatch to the chosen interactive wizard
    dispatch = {
        "create": lambda: interactive_create_app(console=out),
        "extra": lambda: interactive_create_extra(console=out),
        "locations": lambda: interactive_manage_locations(console=out),
        "sync": lambda: interactive_sync_dotfiles(console=out),
    }
    handler = dispatch.get(selected["value"])
    if handler:
        handler()


if __name__ == "__main__":
    main()
