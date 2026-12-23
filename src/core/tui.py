"""Interactive TUI menus, radio selectors, multi-checkboxes, inputs, and confirmations.

Re-exports low-level primitives (tui_primitives.py) and the hierarchical app
selector (tui_selector.py) to provide a single ergonomic facade for callers.
"""

from typing import Any, Callable, Dict, List, Optional

from src.core.console import ConsoleWriter, default_console
from src.core.tui_primitives import (
    C_BLUE,
    C_BOLD,
    C_CYAN,
    C_DIM,
    C_GRAY,
    C_GREEN,
    C_INV,
    C_MAGENTA,
    C_RED,
    C_RESET,
    C_WHITE,
    C_YELLOW,
    CATEGORY_NAMES,
    apply_navigation_key,
    calculate_viewport,
    clear_screen,
    get_terminal_dimensions,
    read_key,
    tui_header,
)
from src.core.tui_selector import run_tui_app_selector

# Re-export full public TUI surface for backward compatibility
__all__ = [
    "C_BLUE", "C_BOLD", "C_CYAN", "C_DIM", "C_GRAY", "C_GREEN", "C_INV",
    "C_MAGENTA", "C_RED", "C_RESET", "C_WHITE", "C_YELLOW", "CATEGORY_NAMES",
    "clear_screen", "get_terminal_dimensions", "calculate_viewport", "read_key",
    "tui_header", "tui_select_menu", "tui_radio_select", "tui_multi_checkbox",
    "tui_input_box", "tui_confirm", "run_tui_app_selector",
]


def _format_badge(badge: str) -> str:
    """Colorize an option badge according to its package-manager source."""
    upper = badge.upper()
    if "WINGET" in upper:
        return f"{C_CYAN}[{upper}]{C_RESET} "
    if "CHOCO" in upper:
        return f"{C_YELLOW}[{upper}]{C_RESET} "
    if "SCOOP" in upper:
        return f"{C_MAGENTA}[{upper}]{C_RESET} "
    return f"{C_GREEN}[{upper}]{C_RESET} "


def tui_select_menu(
    title: str,
    options: List[Dict[str, Any]],
    subtitle: str = "Use ↑ / ↓ to move, ENTER to select, ESC to cancel",
    allow_custom: bool = False,
    custom_label: str = "[ M ] Manual Installer / Local File",
    console: Optional[ConsoleWriter] = None,
) -> Optional[Dict[str, Any]]:
    """Render an interactive single-choice menu with dynamic viewport scrolling."""
    out = console or default_console()
    if not options and not allow_custom:
        return None

    # Append manual local-installer option when requested by the caller
    items = list(options)
    if allow_custom:
        items.append(
            {
                "label": custom_label,
                "badge": "LOCAL",
                "detail": "Local file on disk (.exe, .msi, .zip, etc.)",
                "value": "custom_local",
            }
        )

    # Interactive selection loop with dynamic viewport window
    current_idx, scroll_start, total = 0, 0, len(items)
    while True:
        clear_screen(console=out)
        tui_header(title, subtitle, console=out)
        # Reserve 10 rows for header, scroll indicators, and footer controls
        _, term_lines = get_terminal_dimensions()
        visible_height = max(5, term_lines - 10)
        start_idx, end_idx = calculate_viewport(current_idx, total, visible_height, scroll_start)
        scroll_start = start_idx

        # Render top scroll marker and visible menu options
        out.write(f"   {C_GRAY}▲ (... {start_idx} more above ...){C_RESET}" if start_idx > 0 else "")
        for idx in range(start_idx, end_idx):
            item = items[idx]
            is_active = idx == current_idx
            cursor = f"{C_YELLOW}{C_BOLD} ▶ {C_RESET}" if is_active else "   "
            badge_str = _format_badge(item["badge"]) if item.get("badge") else ""
            label = item.get("label", "")
            detail = f"{C_GRAY}{item.get('detail', '')}{C_RESET}" if "detail" in item else ""
            if is_active:
                out.write(f"{cursor}{badge_str}{C_BOLD}{C_INV} {label:<34} {C_RESET} {detail}")
            else:
                out.write(f"{cursor}{badge_str}{C_WHITE}{label:<36}{C_RESET} {detail}")

        # Render bottom scroll marker and keyboard hint bar
        out.write(
            f"   {C_GRAY}▼ (... {total - end_idx} more below ...){C_RESET}" if end_idx < total else ""
        )
        out.write(f"\n{C_GRAY}{'─' * 86}{C_RESET}")
        out.write(
            f"  {C_YELLOW}Controls:{C_RESET} {C_BOLD}↑/↓{C_RESET} Navigate  |  "
            f"{C_BOLD}ENTER{C_RESET} Select  |  {C_BOLD}ESC / Q{C_RESET} Cancel"
        )

        # Dispatch navigation, confirm, or cancel keypress
        key = read_key()
        nav_idx = apply_navigation_key(key, current_idx, total, visible_height)
        if nav_idx is not None:
            current_idx = nav_idx
        elif key == "ENTER":
            clear_screen(console=out)
            return items[current_idx]
        elif key in ("ESC", "QUIT"):
            clear_screen(console=out)
            return None


def tui_radio_select(
    title: str,
    options: List[Dict[str, Any]],
    default_value: Any = None,
    subtitle: str = "Use ↑ / ↓ to switch option (●) and ENTER to confirm",
    console: Optional[ConsoleWriter] = None,
) -> Optional[Dict[str, Any]]:
    """Render an interactive radio-button selector with dynamic viewport scrolling."""
    out = console or default_console()
    if not options:
        return None

    # Pre-select the option matching default_value when provided
    items = list(options)
    current_idx = next(
        (i for i, opt in enumerate(items) if opt.get("value") == default_value),
        0,
    )
    scroll_start, total = 0, len(items)

    # Interactive radio-selection loop
    while True:
        clear_screen(console=out)
        tui_header(title, subtitle, console=out)
        _, term_lines = get_terminal_dimensions()
        visible_height = max(5, term_lines - 10)
        start_idx, end_idx = calculate_viewport(current_idx, total, visible_height, scroll_start)
        scroll_start = start_idx

        # Render radio options with filled (●) vs empty (○) indicators
        out.write(f"   {C_GRAY}▲ (... {start_idx} more above ...){C_RESET}" if start_idx > 0 else "")
        for idx in range(start_idx, end_idx):
            item = items[idx]
            is_active = idx == current_idx
            cursor = f"{C_YELLOW}{C_BOLD}▶{C_RESET}" if is_active else " "
            radio_icon = f"{C_GREEN}{C_BOLD}(●){C_RESET}" if is_active else f"{C_GRAY}(○){C_RESET}"
            badge_str = f"{C_MAGENTA}[{item['badge'].upper()}]{C_RESET} " if item.get("badge") else ""
            label = item.get("label", "")
            detail = f"{C_GRAY}{item.get('detail', '')}{C_RESET}" if "detail" in item else ""
            if is_active:
                out.write(f" {cursor} {radio_icon} {badge_str}{C_BOLD}{C_INV} {label:<34} {C_RESET} {detail}")
            else:
                out.write(f" {cursor} {radio_icon} {badge_str}{C_WHITE}{label:<36}{C_RESET} {detail}")

        # Render footer and process navigation or confirm keypress
        out.write(
            f"   {C_GRAY}▼ (... {total - end_idx} more below ...){C_RESET}" if end_idx < total else ""
        )
        out.write(f"\n{C_GRAY}{'─' * 86}{C_RESET}")
        out.write(
            f"  {C_YELLOW}Controls:{C_RESET} {C_BOLD}↑/↓{C_RESET} Move  |  "
            f"{C_BOLD}ENTER{C_RESET} Confirm  |  {C_BOLD}ESC / Q{C_RESET} Back"
        )

        key = read_key()
        nav_idx = apply_navigation_key(key, current_idx, total, visible_height)
        if nav_idx is not None:
            current_idx = nav_idx
        elif key in ("ENTER", "ESC", "QUIT"):
            clear_screen(console=out)
            return items[current_idx]


def tui_multi_checkbox(
    title: str,
    items: List[Dict[str, Any]],
    subtitle: str = "Use ↑ / ↓ to move, SPACE to toggle, ENTER to confirm",
    console: Optional[ConsoleWriter] = None,
) -> List[Dict[str, Any]]:
    """Render an interactive multi-checkbox selector and return checked raw items."""
    out = console or default_console()
    if not items:
        return []

    # Normalize incoming items into mutable checkbox state entries
    state_items = [
        {
            "label": it.get("label", it.get("name", it.get("app_name", ""))),
            "detail": it.get("detail", it.get("id", "")),
            "selected": it.get("selected", False),
            "raw": it.get("raw", it),
        }
        for it in items
    ]
    current_idx, scroll_start, total = 0, 0, len(state_items)

    # Interactive multi-select loop supporting SPACE, A (all), N (none), ENTER
    while True:
        clear_screen(console=out)
        tui_header(title, subtitle, console=out)
        sel_count = sum(1 for x in state_items if x["selected"])
        out.write(f"  {C_CYAN}Selected items:{C_RESET} {C_BOLD}{sel_count}/{total}{C_RESET}\n")

        # Compute visible slice and draw checkbox rows
        _, term_lines = get_terminal_dimensions()
        visible_height = max(5, term_lines - 12)
        start_idx, end_idx = calculate_viewport(current_idx, total, visible_height, scroll_start)
        scroll_start = start_idx

        out.write(f"   {C_GRAY}▲ (... {start_idx} more above ...){C_RESET}" if start_idx > 0 else "")
        for idx in range(start_idx, end_idx):
            item = state_items[idx]
            is_active = idx == current_idx
            cursor = f"{C_YELLOW}{C_BOLD}▶{C_RESET}" if is_active else " "
            chk = f"{C_GREEN}{C_BOLD}[x]{C_RESET}" if item["selected"] else f"{C_GRAY}[ ]{C_RESET}"
            detail = f"{C_GRAY}({item['detail']}){C_RESET}" if item["detail"] else ""
            if is_active:
                out.write(f" {cursor} {chk} {C_BOLD}{C_INV} {item['label']:<34} {C_RESET} {detail}")
            else:
                out.write(f" {cursor} {chk} {C_WHITE}{item['label']:<36}{C_RESET} {detail}")

        # Render bottom scroll indicator and shortcut footer
        out.write(
            f"   {C_GRAY}▼ (... {total - end_idx} more below ...){C_RESET}" if end_idx < total else ""
        )
        out.write(f"\n{C_GRAY}{'─' * 86}{C_RESET}")
        out.write(
            f"  {C_YELLOW}Controls:{C_RESET} {C_BOLD}SPACE{C_RESET}=Toggle | "
            f"{C_BOLD}A{C_RESET}=All | {C_BOLD}N{C_RESET}=None | {C_BOLD}ENTER{C_RESET}=Confirm"
        )

        # Process toggle, bulk-select, navigation, or confirm keypress
        key = read_key()
        nav_idx = apply_navigation_key(key, current_idx, total, visible_height)
        if nav_idx is not None:
            current_idx = nav_idx
        elif key == "SPACE":
            state_items[current_idx]["selected"] = not state_items[current_idx]["selected"]
        elif key == "A":
            for entry in state_items:
                entry["selected"] = True
        elif key == "N":
            for entry in state_items:
                entry["selected"] = False
        elif key == "ENTER":
            clear_screen(console=out)
            return [entry["raw"] for entry in state_items if entry["selected"]]
        elif key in ("ESC", "QUIT"):
            clear_screen(console=out)
            return []


def tui_input_box(
    title: str,
    prompt_text: str,
    default_val: str = "",
    subtitle: str = "Type your value and press ENTER to confirm",
    console: Optional[ConsoleWriter] = None,
    input_fn: Callable[[], str] = input,
) -> str:
    """Render a framed prompt box and return user input or default_val."""
    out = console or default_console()
    clear_screen(console=out)
    tui_header(title, subtitle, console=out)
    out.write(f"  {C_CYAN}{prompt_text}{C_RESET}")
    if default_val:
        out.write(f"  {C_GRAY}(Press ENTER to keep default: {C_WHITE}{default_val}{C_GRAY}){C_RESET}")
    out.write(f"\n  {C_YELLOW}❯{C_RESET} ", end="", flush=True)
    try:
        val = input_fn().strip()
    except (EOFError, KeyboardInterrupt):
        return default_val
    return val if val else default_val


def tui_confirm(
    title: str,
    question: str,
    default_yes: bool = True,
    console: Optional[ConsoleWriter] = None,
) -> bool:
    """Render a Yes/No interactive confirmation prompt."""
    out = console or default_console()
    selected_yes = default_yes

    # Prompt user with highlighted Yes / No buttons and keyboard shortcuts
    while True:
        clear_screen(console=out)
        tui_header(title, "Use ← / → to switch option and ENTER to confirm", console=out)
        out.write(f"  {C_WHITE}{C_BOLD}{question}{C_RESET}\n")

        # Highlight whichever button is currently focused
        yes_style = (
            f"{C_GREEN}{C_BOLD}{C_INV}  [ Yes ]  {C_RESET}"
            if selected_yes
            else f"{C_GRAY}   [ Yes ]   {C_RESET}"
        )
        no_style = (
            f"{C_RED}{C_BOLD}{C_INV}  [ No ]  {C_RESET}"
            if not selected_yes
            else f"{C_GRAY}   [ No ]   {C_RESET}"
        )
        out.write(f"         {yes_style}      {no_style}\n")
        out.write(f"{C_GRAY}{'─' * 86}{C_RESET}")
        out.write(
            f"  {C_YELLOW}Controls:{C_RESET} {C_BOLD}← / →{C_RESET} Switch  |  "
            f"{C_BOLD}ENTER{C_RESET} Confirm  |  {C_BOLD}Y / N{C_RESET} Shortcut"
        )

        key = read_key()
        if key in ("LEFT", "RIGHT"):
            selected_yes = not selected_yes
        elif key in ("y", "Y", "s", "S"):
            clear_screen(console=out)
            return True
        elif key in ("n", "N"):
            clear_screen(console=out)
            return False
        elif key == "ENTER":
            clear_screen(console=out)
            return selected_yes
        elif key in ("ESC", "QUIT"):
            clear_screen(console=out)
            return default_yes
