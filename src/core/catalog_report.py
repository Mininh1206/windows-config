"""Terminal report renderer for catalog validation results.

Separated from catalog_validator.py to enforce Single Responsibility (SRP):
validation logic stays pure while ANSI table formatting lives here.
"""

from typing import Dict, List, Optional

from src.core.console import ConsoleWriter, default_console
from src.core.tui import (
    C_BLUE,
    C_BOLD,
    C_CYAN,
    C_GREEN,
    C_RED,
    C_RESET,
    C_WHITE,
    C_YELLOW,
    tui_header,
)


def print_validation_report(
    results: List[Dict],
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Render a colorized diagnostic table of catalog validation findings."""
    out = console or default_console()
    total = len(results)
    valid_count = sum(1 for item in results if item["valid"] and not item["errors"])
    warning_count = sum(1 for item in results if item["warnings"])
    error_count = sum(1 for item in results if not item["valid"] or item["errors"])

    # Emit header card summarizing total counts across the catalog
    tui_header(
        "CATALOG DIAGNOSTICS & VALIDATION REPORT",
        f"Scanned: {total} apps | Valid: {valid_count} | Warnings: {warning_count} | Errors: {error_count}",
    )

    # Render table borders and column headings
    out.write(f"{C_BOLD}{C_BLUE}╔═{'═' * 32}═╦═{'═' * 16}═╦═{'═' * 32}═╗{C_RESET}")
    out.write(
        f"{C_BOLD}{C_BLUE}║{C_WHITE} {'APPLICATION':<32} {C_BLUE}║"
        f"{C_WHITE} {'STATUS':<16} {C_BLUE}║"
        f"{C_WHITE} {'DETAILS / SUGGESTIONS':<32} {C_BLUE}║{C_RESET}"
    )
    out.write(f"{C_BOLD}{C_BLUE}╠═{'═' * 32}═╬═{'═' * 16}═╬═{'═' * 32}═╣{C_RESET}")

    # Render one status row per app or nested extra
    for item in results:
        prefix = "  └─ " if item.get("is_extra") else ""
        app_label = f"{prefix}{item['name']} ({item['app_id']})"[:32]
        if not item["valid"] or item["errors"]:
            status_badge = f"{C_RED}{C_BOLD}[  ERROR  ]{C_RESET}"
            detail = "; ".join(item["errors"])
        elif item["warnings"]:
            status_badge = f"{C_YELLOW}[ WARNING ]{C_RESET}"
            detail = "; ".join(item["warnings"])
        else:
            status_badge = f"{C_GREEN}[  VALID  ]{C_RESET}"
            detail = "OK (Schema & files intact)"

        if item["suggestions"]:
            detail += f" | {'; '.join(item['suggestions'])}"

        out.write(
            f"{C_BLUE}║{C_RESET} {app_label:<32} {C_BLUE}║{C_RESET} "
            f"{status_badge:<16} {C_BLUE}║{C_RESET} {detail[:32]:<32} {C_BLUE}║{C_RESET}"
        )

    out.write(f"{C_BOLD}{C_BLUE}╚═{'═' * 32}═╩═{'═' * 16}═╩═{'═' * 32}═╝{C_RESET}\n")

    # Emit detailed breakdown for any manifest with errors or repair suggestions
    errors_list = [item for item in results if item["errors"] or item["suggestions"]]
    if errors_list:
        out.write(f"{C_YELLOW}{C_BOLD}Error Details & Repair Suggestions:{C_RESET}")
        for err in errors_list:
            out.write(f"  * {C_WHITE}{C_BOLD}{err['name']}{C_RESET} ({err['app_id']}):")
            for msg in err["errors"]:
                out.write(f"    {C_RED}x Error:{C_RESET} {msg}")
            for sugg in err["suggestions"]:
                out.write(f"    {C_CYAN}-> Suggestion:{C_RESET} {sugg}")
        out.write("")
