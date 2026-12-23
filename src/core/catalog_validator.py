"""Automated catalog validator for application and extra manifests.

Validates manifest schemas, required fields, nesting limits for extras,
package-manager identifiers (with optional live Winget verification), static
dotfile references, and post-install command hygiene.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

# Ensure UTF-8 encoding when invoked directly from Windows consoles
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APPS_DIR = os.path.join(PROJECT_ROOT, "apps")
INSTALLERS_DIR = os.path.join(PROJECT_ROOT, "instaladores")

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.core.catalog_report import print_validation_report
from src.core.multi_search import search_winget

# Canonical category folder names under apps/
VALID_CATEGORIES = {
    "ux_ui",
    "ides",
    "frameworks",
    "herramientas",
    "vms",
    "agil",
    "navegadores",
    "utilidades",
    "juegos",
}

# Install types that require a non-empty package identifier or binary reference
_PACKAGE_ID_REQUIRED_TYPES = {"choco", "scoop", "cargo", "ptr"}
_BINARY_INSTALL_TYPES = {"exe", "msi", "zip", "portable"}


def check_winget_id_online(winget_id: str, timeout_sec: int = 6) -> bool:
    """Verify whether a Winget package identifier exists in online repositories."""
    if not shutil.which("winget") or not winget_id:
        return False
    try:
        cmd = [
            "winget",
            "show",
            "--id",
            winget_id,
            "--exact",
            "--accept-source-agreements",
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            errors="ignore",
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _validate_core_fields(
    manifest: Dict,
    app_folder: str,
    is_extra: bool,
    result: Dict,
) -> None:
    """Validate mandatory top-level fields and enforce 1-level extra nesting."""
    app_id = manifest.get("id")
    app_name = manifest.get("name", app_id)
    category = manifest.get("category")
    priority = manifest.get("priority")

    result["app_id"] = app_id or result["app_id"]
    result["name"] = app_name or result["name"]

    # Check mandatory identity, category, and priority bounds
    if not app_id:
        result["valid"] = False
        result["errors"].append("Missing required field 'id'")
    if not app_name:
        result["valid"] = False
        result["errors"].append("Missing required field 'name'")
    if category not in VALID_CATEGORIES:
        result["valid"] = False
        result["errors"].append(
            f"Invalid category '{category}'. Allowed: {sorted(VALID_CATEGORIES)}"
        )
    if priority is None or not isinstance(priority, int) or priority < 0 or priority > 4:
        result["valid"] = False
        result["errors"].append(f"Invalid priority '{priority}'. Must be integer 0..4")

    # Enforce maximum 1-level nesting for extras/ submodules
    if is_extra and os.path.exists(os.path.join(app_folder, "extras")):
        result["valid"] = False
        result["errors"].append(
            "Invalid structure: an extra cannot contain a nested 'extras/' directory"
        )


def _validate_install_source(
    manifest: Dict,
    check_online: bool,
    installers_dir: str,
    result: Dict,
) -> None:
    """Validate install.type and its required package_id, URL, or local installer."""
    install_meta = manifest.get("install", {})
    install_type = install_meta.get("type", "winget")
    package_id = (
        install_meta.get("package_id")
        or install_meta.get("winget_id")
        or install_meta.get("choco_id")
        or install_meta.get("scoop_id")
        or install_meta.get("local_installer")
    )
    url_inst = install_meta.get("url")

    # 1. Winget source validation with optional live lookup
    if install_type == "winget":
        if not package_id:
            result["valid"] = False
            result["errors"].append("Type 'winget' requires 'install.package_id' (or 'winget_id')")
        elif check_online and not check_winget_id_online(package_id):
            result["valid"] = False
            result["errors"].append(f"Winget ID '{package_id}' not found online")
            candidates = search_winget(result["name"])
            if candidates:
                sugg_ids = [cand["id"] for cand in candidates[:3]]
                result["suggestions"].append(f"Suggested Winget IDs: {', '.join(sugg_ids)}")
        return

    # 2. Local or downloadable binary installers
    if install_type in _BINARY_INSTALL_TYPES:
        if not package_id and not url_inst:
            result["valid"] = False
            result["errors"].append(
                f"Type '{install_type}' requires 'install.package_id' or 'install.url'"
            )
        elif package_id and not url_inst:
            inst_path = os.path.join(installers_dir, package_id)
            if not os.path.exists(inst_path):
                result["warnings"].append(
                    f"Local installer '{package_id}' not present in installers directory"
                )
        return

    # 3. Other package managers (choco, scoop, cargo, ptr)
    if install_type in _PACKAGE_ID_REQUIRED_TYPES and not package_id:
        result["valid"] = False
        result["errors"].append(f"Type '{install_type}' requires 'install.package_id'")


def _validate_config_section(manifest: Dict, app_folder: str, result: Dict) -> None:
    """Validate post-install commands and declared static dotfile sources."""
    config_meta = manifest.get("config", {})

    # Reject unresolved $PSScriptRoot references in inline commands
    for cmd in config_meta.get("commands", []):
        if "$PSScriptRoot" in cmd:
            result["valid"] = False
            result["errors"].append(
                "Command contains '$PSScriptRoot' (omit when configure.ps1 exists)"
            )

    if not config_meta.get("has_direct_config"):
        return

    # Confirm every declared static source file exists in files/
    files_dir = os.path.join(app_folder, "files")
    for rule in config_meta.get("files", []):
        src_file = rule.get("source")
        if not src_file:
            result["valid"] = False
            result["errors"].append("File rule is missing required 'source' field")
            continue
        if not os.path.exists(os.path.join(files_dir, src_file)):
            result["valid"] = False
            result["errors"].append(f"Static file '{src_file}' does not exist in {files_dir}")


def validate_app_manifest(
    app_folder: str,
    check_online: bool = False,
    is_extra: bool = False,
    parent_app_id: Optional[str] = None,
    installers_dir: str = INSTALLERS_DIR,
) -> Dict:
    """Validate a single app or extra directory and return a structured report."""
    manifest_path = os.path.join(app_folder, "manifest.json")
    result: Dict = {
        "folder": app_folder,
        "app_id": os.path.basename(app_folder),
        "name": os.path.basename(app_folder),
        "is_extra": is_extra,
        "parent_app_id": parent_app_id,
        "valid": True,
        "errors": [],
        "warnings": [],
        "suggestions": [],
    }

    # Ensure manifest.json exists and parses as valid JSON
    if not os.path.exists(manifest_path):
        result["valid"] = False
        result["errors"].append("Missing manifest.json in directory")
        return result

    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        result["valid"] = False
        result["errors"].append(f"JSON syntax error: {exc}")
        return result

    # Run modular schema, install-source, and config checks
    _validate_core_fields(manifest, app_folder, is_extra, result)
    _validate_install_source(manifest, check_online, installers_dir, result)
    _validate_config_section(manifest, app_folder, result)
    return result


def validate_catalog(
    apps_base_dir: str = APPS_DIR,
    specific_apps: Optional[List[str]] = None,
    check_online: bool = False,
    installers_dir: str = INSTALLERS_DIR,
) -> List[Dict]:
    """Validate every application and extra manifest under apps_base_dir."""
    results: List[Dict] = []
    if not os.path.exists(apps_base_dir):
        return results

    # Discover all matching top-level app folders across valid categories
    app_folders = []
    for cat in os.listdir(apps_base_dir):
        cat_dir = os.path.join(apps_base_dir, cat)
        if not os.path.isdir(cat_dir) or cat not in VALID_CATEGORIES:
            continue
        for app in os.listdir(cat_dir):
            app_dir = os.path.join(cat_dir, app)
            if not (os.path.isdir(app_dir) and os.path.exists(os.path.join(app_dir, "manifest.json"))):
                continue
            if specific_apps and not (
                app in specific_apps or any(spec.lower() in app.lower() for spec in specific_apps)
            ):
                continue
            app_folders.append(app_dir)

    # Validate each app followed immediately by its nested extras/
    for folder in sorted(app_folders):
        res = validate_app_manifest(
            folder,
            check_online=check_online,
            is_extra=False,
            installers_dir=installers_dir,
        )
        results.append(res)

        extras_dir = os.path.join(folder, "extras")
        if os.path.exists(extras_dir) and os.path.isdir(extras_dir):
            parent_app_id = res.get("app_id", os.path.basename(folder))
            for extra_item in sorted(os.listdir(extras_dir)):
                extra_path = os.path.join(extras_dir, extra_item)
                if os.path.isdir(extra_path) and os.path.exists(
                    os.path.join(extra_path, "manifest.json")
                ):
                    results.append(
                        validate_app_manifest(
                            extra_path,
                            check_online=check_online,
                            is_extra=True,
                            parent_app_id=parent_app_id,
                            installers_dir=installers_dir,
                        )
                    )

    return results


def main() -> None:
    """CLI entry point for standalone catalog validation."""
    parser = argparse.ArgumentParser(
        description="Windows 11 Configurator Application Catalog Validator"
    )
    parser.add_argument(
        "--apps",
        nargs="*",
        help="Optional list of application IDs to validate (default: all)",
    )
    parser.add_argument(
        "--check-online",
        "-o",
        action="store_true",
        help="Verify Winget package IDs against online repositories",
    )
    args = parser.parse_args()

    results = validate_catalog(
        APPS_DIR,
        specific_apps=args.apps,
        check_online=args.check_online,
    )
    print_validation_report(results)

    has_errors = any(not item["valid"] or item["errors"] for item in results)
    sys.exit(1 if has_errors else 0)


if __name__ == "__main__":
    main()
