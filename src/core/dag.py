"""Dependency graph (DAG) resolution and topological ordering engine.

Resolves explicit manifest dependencies, implicit parent-extra relationships,
and implicit package-manager prerequisites, then outputs an installation order
that respects both dependency constraints and phase priorities.
"""

from typing import Dict, List

# Maps install.type values to the catalog ID of their required package manager
PACKAGE_MANAGER_DEPS: Dict[str, str] = {
    "choco": "chocolatey",
    "scoop": "scoop",
    "cargo": "cargo_binstall",
    "ptr": "ptr",
}


def resolve_app_dependencies_and_order(
    selected_apps: List[Dict],
    all_apps: List[Dict],
) -> List[Dict]:
    """Resolve all transitive dependencies and return a topologically sorted list.

    Auto-includes missing prerequisites (explicit depends_on, parent apps for
    extras, and implicit package managers) while preserving phase priority order
    (0: Shell/Managers, 1: Runtimes, 2: Tools, 3: Applications).
    """
    all_map = {item["manifest"]["id"]: item for item in all_apps}
    selected_ids = {item["manifest"]["id"] for item in selected_apps}

    def _get_all_dependencies(app_dict: Dict) -> List[str]:
        manifest = app_dict["manifest"]
        deps = list(manifest.get("depends_on", []))

        # 1. Implicit parent-app dependency for modular extras
        parent_id = app_dict.get("parent_app_id") or manifest.get("parent_app")
        if parent_id and parent_id not in deps and parent_id in all_map:
            deps.append(parent_id)

        # 2. Implicit package-manager dependency inferred from install.type
        install_meta = manifest.get("install", {})
        inst_type = install_meta.get("type", "").lower()
        if inst_type in PACKAGE_MANAGER_DEPS:
            mgr_id = PACKAGE_MANAGER_DEPS[inst_type]
            if mgr_id in all_map and mgr_id not in deps and mgr_id != manifest.get("id"):
                deps.append(mgr_id)

        return deps

    # 1. Breadth-first expansion to pull in all transitive dependencies
    to_process = list(selected_ids)
    expanded_ids = set(selected_ids)

    while to_process:
        curr_id = to_process.pop(0)
        if curr_id in all_map:
            for dep_id in _get_all_dependencies(all_map[curr_id]):
                if dep_id not in expanded_ids:
                    expanded_ids.add(dep_id)
                    to_process.append(dep_id)

    # 2. Collect all items that must be ordered
    items_to_sort = [all_map[aid] for aid in expanded_ids if aid in all_map]

    # 3. Depth-first topological sort with cycle protection
    sorted_items: List[Dict] = []
    visited = set()
    visiting = set()

    def _visit(app_id: str) -> None:
        if app_id in visiting:
            # Break dependency cycles gracefully without infinite recursion
            return
        if app_id not in visited and app_id in all_map:
            visiting.add(app_id)
            for dep_id in _get_all_dependencies(all_map[app_id]):
                if dep_id in expanded_ids:
                    _visit(dep_id)
            visiting.remove(app_id)
            visited.add(app_id)
            sorted_items.append(all_map[app_id])

    # Sort candidates by ascending priority; extras run immediately after their tier
    def _sort_key(item: Dict) -> float:
        priority = item["manifest"].get("priority", 3)
        is_extra_offset = (
            0.5 if (item.get("is_extra") or item["manifest"].get("parent_app")) else 0.0
        )
        return priority + is_extra_offset

    for item in sorted(items_to_sort, key=_sort_key):
        _visit(item["manifest"]["id"])

    return sorted_items
