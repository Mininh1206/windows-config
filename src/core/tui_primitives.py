"""Low-level TUI primitives: ANSI tokens, viewport math, keyboard input, and headers.

Shared by all interactive TUI menus and tree selectors so navigation mechanics
and terminal sizing stay consistent across the entire application.
"""

import shutil
import sys
from typing import Dict, Optional, Tuple

from src.core.console import ConsoleWriter, default_console
from src.core.ui import (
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
)

# Canonical ordered category display labels shown in the interactive tree
CATEGORY_ORDER = [
    "ux_ui",
    "ides",
    "frameworks",
    "herramientas",
    "vms",
    "agil",
    "navegadores",
    "utilidades",
    "juegos",
]

CATEGORY_NAMES: Dict[str, str] = {
    "ux_ui": "1. UX/UI & Terminal Customization",
    "ides": "2. IDEs & Code Editors",
    "frameworks": "3. Languages, SDKs & Frameworks",
    "herramientas": "4. Developer Tools & Runtimes",
    "vms": "5. Virtualization & Subsystems",
    "agil": "6. Productivity & Agile Management",
    "navegadores": "7. Web Browsers",
    "utilidades": "8. System Tools & Utilities",
    "juegos": "9. Games, Launchers & Emulators",
}

# Re-export ANSI color constants for convenient imports across TUI modules
__all__ = [
    "C_BLUE",
    "C_BOLD",
    "C_CYAN",
    "C_DIM",
    "C_GRAY",
    "C_GREEN",
    "C_INV",
    "C_MAGENTA",
    "C_RED",
    "C_RESET",
    "C_WHITE",
    "C_YELLOW",
    "CATEGORY_ORDER",
    "CATEGORY_NAMES",
    "clear_screen",
    "get_terminal_dimensions",
    "calculate_viewport",
    "apply_navigation_key",
    "read_key",
    "tui_header",
]


def clear_screen(console: Optional[ConsoleWriter] = None) -> None:
    """Clear the terminal viewport and move the cursor to the top-left corner."""
    out = console or default_console()
    out.write("\033[H\033[2J", end="", flush=True)


def get_terminal_dimensions() -> Tuple[int, int]:
    """Return current (columns, lines) of the terminal with a safe 86x24 fallback."""
    try:
        size = shutil.get_terminal_size(fallback=(86, 24))
        return size.columns, size.lines
    except OSError:
        return 86, 24


def calculate_viewport(
    current_idx: int,
    total_items: int,
    visible_height: int,
    previous_start: int = 0,
) -> Tuple[int, int]:
    """Compute the visible slice [start_idx, end_idx) keeping current_idx in view."""
    if total_items <= visible_height:
        return 0, total_items

    start = previous_start
    # Scroll upward when cursor moves above the top of the window
    if current_idx < start:
        start = current_idx
    # Scroll downward when cursor moves past the bottom of the window
    elif current_idx >= start + visible_height:
        start = current_idx - visible_height + 1

    # Clamp bounds so the window always stays within [0, total_items]
    start = max(0, min(start, total_items - visible_height))
    end = min(total_items, start + visible_height)
    return start, end


def apply_navigation_key(
    key: str,
    current_idx: int,
    total: int,
    visible_height: int,
) -> Optional[int]:
    """Return the updated index for standard list navigation keys, or None."""
    # Map standard list-navigation keys to bounded target indices
    if total <= 0:
        return 0
    # Wrap vertically at list boundaries for quick keyboard cycling
    if key == "UP":
        return (current_idx - 1) % total
    if key == "DOWN":
        return (current_idx + 1) % total
    if key == "PAGE_UP":
        return max(0, current_idx - visible_height)
    if key == "PAGE_DOWN":
        return min(total - 1, current_idx + visible_height)
    if key == "HOME":
        return 0
    if key == "END":
        return total - 1
    return None


def read_key() -> str:
    """Read a single interactive keypress on Windows via msvcrt."""
    try:
        import msvcrt

        ch = msvcrt.getch()
        # Extended arrow/navigation keys start with a 0x00 or 0xe0 prefix byte
        if ch in (b"\x00", b"\xe0"):
            ext_map = {
                b"H": "UP",
                b"P": "DOWN",
                b"K": "LEFT",
                b"M": "RIGHT",
                b"I": "PAGE_UP",
                b"Q": "PAGE_DOWN",
                b"G": "HOME",
                b"O": "END",
            }
            return ext_map.get(msvcrt.getch(), "SPECIAL")

        simple_map = {
            b"\r": "ENTER",
            b"\n": "ENTER",
            b" ": "SPACE",
            b"\x1b": "ESC",
            b"a": "A",
            b"A": "A",
            b"n": "N",
            b"N": "N",
            b"q": "QUIT",
            b"Q": "QUIT",
            b"y": "Y",
            b"Y": "Y",
            b"s": "S",
            b"S": "S",
            b"\x08": "BACKSPACE",
        }
        if ch in simple_map:
            return simple_map[ch]
        return ch.decode("utf-8", errors="ignore") or "OTHER"
    except Exception:
        return "OTHER"


def tui_header(
    title: str,
    subtitle: str = "",
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Render a responsive framed TUI header box."""
    out = console or default_console()
    cols, _ = get_terminal_dimensions()
    width = max(70, min(cols - 2, 88))
    out.write(f"{C_CYAN}{C_BOLD}╔{'═' * (width - 2)}╗{C_RESET}")
    out.write(f"{C_CYAN}{C_BOLD}║ {C_YELLOW}{title.center(width - 4)}{C_CYAN} ║{C_RESET}")
    if subtitle:
        out.write(
            f"{C_CYAN}{C_BOLD}║ {C_WHITE}{C_DIM}{subtitle.center(width - 4)}"
            f"{C_RESET}{C_CYAN}{C_BOLD} ║{C_RESET}"
        )
    out.write(f"{C_CYAN}{C_BOLD}╚{'═' * (width - 2)}╝{C_RESET}\n")
