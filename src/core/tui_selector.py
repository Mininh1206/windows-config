"""Interactive hierarchical application and extras tree selector for the TUI.

Builds a category -> app -> extra tree from discovered catalog manifests,
renders a responsive scrolling viewport, and enforces parent-child toggle rules.
"""

from typing import Dict, List, Optional, Tuple

from src.core.console import ConsoleWriter, default_console
from src.core.tui_primitives import (
    C_BOLD,
    C_CYAN,
    C_GRAY,
    C_GREEN,
    C_INV,
    C_MAGENTA,
    C_RED,
    C_RESET,
    C_WHITE,
    C_YELLOW,
    CATEGORY_NAMES,
    CATEGORY_ORDER,
    apply_navigation_key,
    calculate_viewport,
    clear_screen,
    get_terminal_dimensions,
    read_key,
    tui_header,
)


def _build_catalog_tree(discovered_apps: List[Dict]) -> Tuple[Dict[str, List[Dict]], List[Dict]]:
    """Group discovered apps by category and flatten into navigable tree nodes."""
    categories_map: Dict[str, List[Dict]] = {}
    for item in discovered_apps:
        manifest = item["manifest"]
        cat = manifest.get("category", "utilidades")
        categories_map.setdefault(cat, [])
        is_disabled = bool(manifest.get("disabled", False) or (manifest.get("enabled") is False))

        # Build selection state for each nested extra under this app
        extras_state = []
        for extra_item in item.get("extras", []):
            e_manifest = extra_item["manifest"]
            e_disabled = bool(
                e_manifest.get("disabled", False) or (e_manifest.get("enabled") is False)
            )
            extras_state.append(
                {
                    "manifest": e_manifest,
                    "folder_path": extra_item["folder_path"],
                    "parent_app_id": manifest.get("id"),
                    "is_extra": True,
                    "selected": not (is_disabled or e_disabled),
                    "disabled": e_disabled,
                    "disabled_reason": e_manifest.get("disabled_reason", "Requires manual installer"),
                }
            )

        categories_map[cat].append(
            {
                "manifest": manifest,
                "folder_path": item["folder_path"],
                "selected": not is_disabled,
                "disabled": is_disabled,
                "disabled_reason": manifest.get(
                    "disabled_reason", "Requires manual installer / account"
                ),
                "extras": extras_state,
                "is_extra": False,
            }
        )

    # Flatten categories, apps, and extras into a single list for cursor navigation
    flat_items: List[Dict] = []
    for cat_key in CATEGORY_ORDER:
        if cat_key not in categories_map:
            continue
        flat_items.append(
            {
                "type": "HEADER",
                "category_key": cat_key,
                "label": CATEGORY_NAMES.get(cat_key, cat_key.upper()),
            }
        )
        for app in categories_map[cat_key]:
            flat_items.append({"type": "APP", "category_key": cat_key, "app_data": app})
            for extra in app.get("extras", []):
                flat_items.append(
                    {
                        "type": "EXTRA",
                        "category_key": cat_key,
                        "extra_data": extra,
                        "parent_app": app,
                    }
                )

    return categories_map, flat_items


def _render_tree_node(
    node: Dict,
    is_cursor: bool,
    categories_map: Dict[str, List[Dict]],
    term_cols: int,
    name_w: int,
    out: ConsoleWriter,
) -> None:
    """Render a single HEADER, APP, or EXTRA node line."""
    cursor_mark = f"{C_YELLOW}{C_BOLD}▶{C_RESET}" if is_cursor else " "

    # Render category section headers with aggregate checkmarks ([x], [-], [ ])
    if node["type"] == "HEADER":
        active_in_cat = [a for a in categories_map[node["category_key"]] if not a["disabled"]]
        all_sel = len(active_in_cat) > 0 and all(a["selected"] for a in active_in_cat)
        some_sel = any(a["selected"] for a in active_in_cat)
        check_icon = "[x]" if all_sel else ("[-]" if some_sel else "[ ]")
        # Highlight the active row using inverse ANSI video
        style = f"{C_BOLD}{C_INV}{C_CYAN}" if is_cursor else f"{C_BOLD}{C_CYAN}"
        sep_line = "─" * min(max(20, term_cols - len(node["label"]) - 18), 40)
        out.write(f" {cursor_mark} {style}{check_icon} ─── {node['label']} {sep_line}{C_RESET}")
        return

    # Render top-level application rows with priority and config badges
    if node["type"] == "APP":
        app = node["app_data"]
        manifest = app["manifest"]
        app_name = manifest.get("name", "Unknown")
        prio_badge = f"{C_MAGENTA}[P{manifest.get('priority', 3)}]{C_RESET}"
        # Render disabled apps dimmed with their explicit disable reason
        if app.get("disabled"):
            style = f"{C_BOLD}{C_INV}{C_GRAY}" if is_cursor else C_GRAY
            reason = f"{C_GRAY}({app.get('disabled_reason', 'Manual')}){C_RESET}"
            out.write(
                f" {cursor_mark}    {C_RED}[-]{C_RESET} {prio_badge} "
                f"{style}{app_name:<{name_w}}{C_RESET} {C_RED}{C_BOLD}[DISABLED]{C_RESET} {reason}"
            )
            return

        # Active apps show [+Config] when direct configuration is declared
        has_cfg = (
            f"{C_GREEN}[+Config]{C_RESET}"
            if manifest.get("config", {}).get("has_direct_config") or manifest.get("has_direct_config")
            else ""
        )
        chk = f"{C_GREEN}{C_BOLD}[x]{C_RESET}" if app["selected"] else f"{C_GRAY}[ ]{C_RESET}"
        style = f"{C_BOLD}{C_INV}{C_WHITE}" if is_cursor else C_WHITE
        out.write(f" {cursor_mark}    {chk} {prio_badge} {style}{app_name:<{name_w}}{C_RESET} {has_cfg}")
        return

    # Render nested EXTRA submodule rows indented beneath their parent app
    extra = node["extra_data"]
    parent = node["parent_app"]
    extra_name = extra["manifest"].get("name", "Extra")
    if extra.get("disabled") or parent.get("disabled"):
        style = f"{C_BOLD}{C_INV}{C_GRAY}" if is_cursor else C_GRAY
        out.write(
            f" {cursor_mark}       {C_RED}[-]{C_RESET} "
            f"{style}└─ [EXTRA] {extra_name:<{name_w - 6}}{C_RESET} {C_RED}[EXTRA DISABLED]{C_RESET}"
        )
        return

    chk = f"{C_CYAN}{C_BOLD}[x]{C_RESET}" if extra["selected"] else f"{C_GRAY}[ ]{C_RESET}"
    has_cfg = (
        f"{C_GREEN}[+Config]{C_RESET}"
        if extra["manifest"].get("config", {}).get("has_direct_config")
        else ""
    )
    style = f"{C_BOLD}{C_INV}{C_CYAN}" if is_cursor else C_CYAN
    out.write(f" {cursor_mark}       {chk} {style}└─ [EXTRA] {extra_name:<{name_w - 6}}{C_RESET} {has_cfg}")


def _toggle_tree_node(node: Dict, categories_map: Dict[str, List[Dict]]) -> None:
    """Toggle selection state for a category header, app, or extra node."""
    # Toggling a header flips every non-disabled app and extra in that category
    if node["type"] == "HEADER":
        active_in_cat = [a for a in categories_map[node["category_key"]] if not a["disabled"]]
        if not active_in_cat:
            return
        target_state = not all(a["selected"] for a in active_in_cat)
        for app in active_in_cat:
            app["selected"] = target_state
            for extra in app.get("extras", []):
                if not extra.get("disabled"):
                    extra["selected"] = target_state
        return

    # Toggling an app cascades its new state down to its enabled extras
    if node["type"] == "APP":
        app = node["app_data"]
        if not app.get("disabled"):
            app["selected"] = not app["selected"]
            for extra in app.get("extras", []):
                if not extra.get("disabled"):
                    extra["selected"] = app["selected"]
        return

    # Toggling an extra only works when both the extra and its parent are enabled
    extra = node["extra_data"]
    parent = node["parent_app"]
    if not extra.get("disabled") and not parent.get("disabled"):
        extra["selected"] = not extra["selected"]
        # Selecting an extra automatically ensures its parent app is selected
        if extra["selected"]:
            parent["selected"] = True


def _collect_selected_items(categories_map: Dict[str, List[Dict]]) -> List[Dict]:
    """Extract the final flat list of selected apps and active extras."""
    selected_final: List[Dict] = []
    for apps in categories_map.values():
        for app in apps:
            if app["selected"] and not app.get("disabled"):
                selected_final.append(
                    {
                        "folder_path": app["folder_path"],
                        "manifest": app["manifest"],
                        "is_extra": False,
                    }
                )
            for extra in app.get("extras", []):
                if extra["selected"] and not extra.get("disabled") and app["selected"]:
                    selected_final.append(
                        {
                            "folder_path": extra["folder_path"],
                            "manifest": extra["manifest"],
                            "parent_app_id": extra.get("parent_app_id"),
                            "is_extra": True,
                        }
                    )
    return selected_final


def run_tui_app_selector(
    discovered_apps: List[Dict],
    console: Optional[ConsoleWriter] = None,
) -> List[Dict]:
    """Run the interactive application & extras selector and return chosen items."""
    out = console or default_console()
    categories_map, flat_items = _build_catalog_tree(discovered_apps)
    if not flat_items:
        return []

    current_idx = 0
    total_nodes = len(flat_items)
    scroll_start = 0

    # Main interactive render-and-input event loop
    while True:
        clear_screen(console=out)
        # Recompute live counters for the header subtitle
        total_apps = sum(len(v) for v in categories_map.values())
        total_extras = sum(sum(len(a.get("extras", [])) for a in v) for v in categories_map.values())
        sel_apps = sum(sum(1 for a in v if a["selected"] and not a["disabled"]) for v in categories_map.values())
        sel_extras = sum(
            sum(sum(1 for e in a.get("extras", []) if e["selected"] and not e["disabled"]) for a in v)
            for v in categories_map.values()
        )
        tui_header(
            "INTERACTIVE APPLICATION & EXTRAS SELECTOR",
            f"Selected: {sel_apps}/{total_apps} apps ({sel_extras}/{total_extras} active extras)",
            console=out,
        )

        # Compute responsive name column width and sliding viewport window
        term_cols, term_lines = get_terminal_dimensions()
        name_w = max(24, min(38, term_cols - 46))
        visible_height = max(6, term_lines - 12)
        start_idx, end_idx = calculate_viewport(current_idx, total_nodes, visible_height, scroll_start)
        scroll_start = start_idx

        # Top scroll boundary indicator
        if start_idx > 0:
            out.write(f"  {C_GRAY}▲ [... {start_idx} more items above - use PgUp or ↑ ...]{C_RESET}")
        else:
            out.write(f"  {C_GRAY}╔═ Start of Catalog ════════════════════════════════════════════════════════╗{C_RESET}")

        for idx in range(start_idx, end_idx):
            _render_tree_node(flat_items[idx], idx == current_idx, categories_map, term_cols, name_w, out)

        # Bottom scroll boundary indicator
        if end_idx < total_nodes:
            out.write(f"  {C_GRAY}▼ [... {total_nodes - end_idx} more items below - use PgDn or ↓ ...]{C_RESET}")
        else:
            out.write(f"  {C_GRAY}╚═ End of Catalog ══════════════════════════════════════════════════════════╝{C_RESET}")

        # Keyboard shortcut footer bar
        out.write(f"\n{C_GRAY}{'─' * min(term_cols - 2, 86)}{C_RESET}")
        out.write(
            f"  {C_YELLOW}Controls:{C_RESET} {C_BOLD}↑/↓{C_RESET}=Move | "
            f"{C_BOLD}PgUp/PgDn{C_RESET}=Page | {C_BOLD}SPACE{C_RESET}=Toggle | "
            f"{C_BOLD}A{C_RESET}=All | {C_BOLD}N{C_RESET}=None | {C_BOLD}ENTER{C_RESET}=Start"
        )

        # Process keypresses for navigation, bulk toggle, confirm, or cancel
        key = read_key()
        nav_idx = apply_navigation_key(key, current_idx, total_nodes, visible_height)
        if nav_idx is not None:
            current_idx = nav_idx
        elif key == "SPACE":
            _toggle_tree_node(flat_items[current_idx], categories_map)
        elif key == "A":
            for apps in categories_map.values():
                for app in apps:
                    if not app.get("disabled"):
                        app["selected"] = True
                        for extra in app.get("extras", []):
                            if not extra.get("disabled"):
                                extra["selected"] = True
        elif key == "N":
            for apps in categories_map.values():
                for app in apps:
                    app["selected"] = False
                    for extra in app.get("extras", []):
                        extra["selected"] = False
        elif key == "ENTER":
            clear_screen(console=out)
            return _collect_selected_items(categories_map)
        elif key in ("ESC", "QUIT"):
            clear_screen(console=out)
            return []
