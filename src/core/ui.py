"""Terminal presentation components for Windows 11 Configurator.

Provides banners, system diagnostics cards, dual real-time progress bars
(global pipeline + per-app step), persistent status badges, and execution
summary tables using an injectable ConsoleWriter.
"""

import sys
from typing import Dict, List, Optional

from src.core.console import ConsoleWriter, default_console
from src.core.locations import detect_system_drives

# Configure UTF-8 and ANSI escape support on Windows terminals
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # Enable ENABLE_VIRTUAL_TERMINAL_PROCESSING (bitmask 7) on stdout handle
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except (AttributeError, OSError):
        pass

# ANSI color tokens shared across CLI and TUI modules
C_CYAN = "\033[96m"
C_BLUE = "\033[94m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_MAGENTA = "\033[95m"
C_GRAY = "\033[90m"
C_WHITE = "\033[97m"
C_BOLD = "\033[1m"
C_DIM = "\033[2m"
C_INV = "\033[7m"
C_RESET = "\033[0m"

# Tracks whether the two-line live progress widget is currently rendered
_DUAL_BAR_ACTIVE = False


def print_banner(console: Optional[ConsoleWriter] = None) -> None:
    """Render the top-level application banner."""
    out = console or default_console()
    width = 86
    title = "WINDOWS 11 CONFIGURATOR - AUTOMATED POST-FORMAT FRAMEWORK".center(width - 4)
    subtitle = "Automated Deployment of Environments, Dotfiles, Apps & Customizations".center(width - 4)
    banner = (
        f"\n{C_CYAN}{C_BOLD}╔{'═' * (width - 2)}╗\n"
        f"║ {C_YELLOW}{title}{C_CYAN} ║\n"
        f"║ {C_WHITE}{C_DIM}{subtitle}{C_RESET}{C_CYAN}{C_BOLD} ║\n"
        f"╚{'═' * (width - 2)}╝{C_RESET}\n"
    )
    out.write(banner)


def print_header(title: str, console: Optional[ConsoleWriter] = None) -> None:
    """Render a centered section divider header."""
    out = console or default_console()
    padded = f" {title.upper()} ".center(86, "═")
    out.write(f"\n{C_CYAN}{C_BOLD}{padded}{C_RESET}\n")


def print_diagnostics_card(
    sys_info: Dict,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Render the host hardware, storage, and privilege diagnostics card."""
    out = console or default_console()
    width = 86
    os_name = sys_info.get("OSName", "Windows 11")
    os_ver = sys_info.get("OSVersion", "")
    cpu_name = sys_info.get("CPUName", "AMD64 / x86_64 Processor")
    ram_total = sys_info.get("TotalRAM_GB", "N/A")
    ram_free = sys_info.get("FreeRAM_GB", "N/A")
    target_drv = sys_info.get("TargetDrive", "C:")
    disk_free = sys_info.get("FreeDiskSpaceGB", 0)
    is_admin = sys_info.get("IsAdmin", False)
    drives_map = sys_info.get("DrivesMap", {})

    admin_badge = (
        f"{C_GREEN}{C_BOLD}[ YES (Administrator) ]{C_RESET}"
        if is_admin
        else f"{C_YELLOW}[ NO (Standard User) ]{C_RESET}"
    )

    if drives_map:
        drives_summary = "  |  ".join(
            f"{k.capitalize()}: {C_BOLD}{v}{C_RESET}" for k, v in drives_map.items()
        )
    else:
        drives_summary = f"{C_BOLD}{target_drv}{C_RESET} ({disk_free} GB free)"

    card = (
        f"{C_BLUE}{C_BOLD}╔══ {C_WHITE}SYSTEM DIAGNOSTICS & REQUIREMENTS{C_BLUE} {'═' * (width - 41)}╗\n"
        f"║                                                                                    ║\n"
        f"║   {C_CYAN}Operating System  :{C_RESET} {C_WHITE}{os_name}{C_RESET} {C_GRAY}(Build {os_ver}){C_RESET}\n"
        f"║   {C_CYAN}Processor         :{C_RESET} {C_WHITE}{cpu_name}{C_RESET}\n"
        f"║   {C_CYAN}System Memory     :{C_RESET} Total {C_BOLD}{ram_total} GB{C_RESET}  |  Available {C_GREEN}{C_BOLD}{ram_free} GB{C_RESET}\n"
        f"║   {C_CYAN}Target Drives     :{C_RESET} {drives_summary}\n"
        f"║   {C_CYAN}Admin Privileges  :{C_RESET} {admin_badge}\n"
        f"║                                                                                    ║\n"
        f"╚{'═' * (width - 2)}╝{C_RESET}"
    )
    out.write(card)


def detect_available_drives() -> List[Dict[str, object]]:
    """Delegate drive discovery to locations.detect_system_drives (DRY)."""
    return detect_system_drives()


def prompt_select_target_drive(default_drive: str = "C:") -> str:
    """Prompt the user interactively to pick a single target drive."""
    from src.core.tui import tui_select_menu

    drives = detect_available_drives()
    options = []
    for drive in drives:
        letter = str(drive["letter"])
        is_def = " (Default)" if letter.upper() == default_drive.upper() else ""
        options.append(
            {
                "label": f"Drive {letter}{is_def}",
                "badge": letter,
                "detail": f"Free Space: {drive['free_gb']} GB",
                "value": letter,
            }
        )

    selected = tui_select_menu(
        "TARGET DRIVE SELECTION",
        options,
        subtitle="Select the drive for portable apps, runtimes, and data",
    )
    return selected["value"] if selected else default_drive.upper()


def render_dual_progress(
    global_current: int,
    global_total: int,
    app_name: str,
    local_step: int,
    total_local_steps: int,
    step_desc: str,
    phase_name: str = "",
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Render two in-place progress bars (global pipeline and active app step)."""
    global _DUAL_BAR_ACTIVE
    out = console or default_console()

    # Build bar 1: global pipeline progress across all queued apps
    bar_width = 24
    global_pct = int((global_current / global_total) * 100) if global_total > 0 else 100
    g_filled = int((global_pct / 100) * bar_width)
    g_bar = "█" * g_filled + "░" * (bar_width - g_filled)
    phase_tag = f" | {C_MAGENTA}{phase_name}{C_RESET}" if phase_name else ""
    line1 = (
        f"  {C_CYAN}[Global]{C_RESET} [{C_CYAN}{g_bar}{C_RESET}] "
        f"{C_BOLD}{global_pct:3d}%{C_RESET} ({global_current}/{global_total} Apps){phase_tag}"
    )

    # Build bar 2: local sub-step progress for the active application
    local_pct = int((local_step / total_local_steps) * 100) if total_local_steps > 0 else 100
    l_filled = int((local_pct / 100) * bar_width)
    l_bar = "█" * l_filled + "░" * (bar_width - l_filled)
    line2 = (
        f"  {C_YELLOW}[Local ]{C_RESET} [{C_YELLOW}{l_bar}{C_RESET}] "
        f"{C_BOLD}{local_pct:3d}%{C_RESET} | {C_WHITE}{app_name[:26]:<26}{C_RESET} "
        f"{C_YELLOW}{step_desc[:32]:<32}{C_RESET}"
    )

    # Move cursor up one line when refreshing an already-drawn dual bar
    prefix = "\033[F\r\033[K" if _DUAL_BAR_ACTIVE else "\r\033[K"
    out.write(f"{prefix}{line1}\n\r\033[K{line2}", end="", flush=True)
    _DUAL_BAR_ACTIVE = True


def render_progress_bar(
    current: int,
    total: int,
    app_name: str,
    status_msg: str,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Backward-compatible single-bar wrapper around render_dual_progress."""
    render_dual_progress(
        global_current=current,
        global_total=total,
        app_name=app_name,
        local_step=1,
        total_local_steps=2,
        step_desc=status_msg,
        console=console,
    )


def finish_progress_item(
    app_name: str,
    success: bool,
    already_installed: bool = False,
    was_configured: bool = False,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Finalize the active item by committing its permanent status badge."""
    global _DUAL_BAR_ACTIVE
    out = console or default_console()

    if already_installed and was_configured and success:
        badge = f"{C_GREEN}{C_BOLD}[ OK (CONFIGURED) ]{C_RESET}"
    elif already_installed and not was_configured:
        badge = f"{C_GRAY}[ ALREADY INSTALLED ]{C_RESET}"
    elif success:
        badge = f"{C_GREEN}{C_BOLD}[    OK (NEW)     ]{C_RESET}"
    else:
        badge = f"{C_RED}{C_BOLD}[      ERROR      ]{C_RESET}"

    clean_app = app_name[:34]
    if _DUAL_BAR_ACTIVE:
        # Overwrite the global line with the final badge and clear the local line
        out.write(
            f"\033[F\r\033[K  {badge} {C_WHITE}{C_BOLD}{clean_app:<34}{C_RESET}\n\r\033[K\n",
            end="",
            flush=True,
        )
        _DUAL_BAR_ACTIVE = False
    else:
        out.write(f"\r  {badge} {C_WHITE}{C_BOLD}{clean_app:<34}{C_RESET}\n", end="", flush=True)


def print_app_badge(status: str) -> str:
    """Map an execution status token to a colorized ANSI badge."""
    upper = status.upper()
    if upper in ("CONFIGURED", "OK (CONFIGURED)"):
        return f"{C_GREEN}[  CONFIGURED  ]{C_RESET}"
    if upper == "INSTALLED":
        return f"{C_GRAY}[   PRESENT    ]{C_RESET}"
    if upper in ("SUCCESS", "NEW"):
        return f"{C_GREEN}{C_BOLD}[   SUCCESS    ]{C_RESET}"
    if upper in ("SIMULATION", "SIMULATED"):
        return f"{C_YELLOW}[  SIMULATED   ]{C_RESET}"
    if upper == "SKIPPED":
        return f"{C_GRAY}[   SKIPPED    ]{C_RESET}"
    if upper in ("ERROR", "FAILED"):
        return f"{C_RED}{C_BOLD}[    ERROR     ]{C_RESET}"
    return f"{C_WHITE}[ {status} ]{C_RESET}"


def print_summary_table(
    results: List[Dict[str, str]],
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Render the final installation and configuration summary table."""
    out = console or default_console()
    out.write("", flush=True)
    print_header("Final Execution Summary", console=out)

    # Render table header borders and column labels
    out.write(f"{C_BOLD}{C_BLUE}╔═{'═' * 34}═╦═{'═' * 15}═╦═{'═' * 15}═╦═{'═' * 18}═╗{C_RESET}")
    out.write(
        f"{C_BOLD}{C_BLUE}║{C_WHITE} {'APPLICATION':<34} {C_BLUE}║"
        f"{C_WHITE} {'INSTALLATION':<15} {C_BLUE}║"
        f"{C_WHITE} {'CONFIGURATION':<15} {C_BLUE}║"
        f"{C_WHITE} {'FINAL STATUS':<18} {C_BLUE}║{C_RESET}"
    )
    out.write(f"{C_BOLD}{C_BLUE}╠═{'═' * 34}═╬═{'═' * 15}═╬═{'═' * 15}═╬═{'═' * 18}═╣{C_RESET}")

    # Render one color-coded row per processed application
    for row in results:
        app_name = row["Application"][:34]
        inst = row["Installed"]
        cfg = row["Configured"]
        badge = print_app_badge(row["Status"])

        inst_lower = inst.lower()
        inst_color = (
            C_GREEN if ("yes" in inst_lower or "new" in inst_lower)
            else (C_GRAY if "present" in inst_lower else (C_YELLOW if "simulated" in inst_lower else C_RED))
        )
        cfg_color = C_GREEN if cfg.lower() == "yes" else (C_GRAY if cfg == "N/A" else C_YELLOW)

        out.write(
            f"{C_BLUE}║{C_RESET} {app_name:<34} {C_BLUE}║{C_RESET} "
            f"{inst_color}{inst:<15}{C_RESET} {C_BLUE}║{C_RESET} "
            f"{cfg_color}{cfg:<15}{C_RESET} {C_BLUE}║{C_RESET} "
            f"{badge:<18} {C_BLUE}║{C_RESET}"
        )

    out.write(f"{C_BOLD}{C_BLUE}╚═{'═' * 34}═╩═{'═' * 15}═╩═{'═' * 15}═╩═{'═' * 18}═╝{C_RESET}\n")
