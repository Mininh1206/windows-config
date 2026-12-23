"""Declarative storage location and multi-drive configuration manager.

Loads drive-mapping profiles from config/locations.json, detects available
Windows volumes, prompts interactively when needed, and exports unified drive
environment variables for downstream installers and hooks.
"""

import json
import os
import shutil
from typing import Dict, List, Optional

from src.core.logger import Logger, get_logger

# Default fallback path to the repository-level locations configuration file
LOCATIONS_CONFIG_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "config", "locations.json")
)

# Canonical default storage pools used when config/locations.json is absent
DEFAULT_LOCATIONS: List[Dict[str, str]] = [
    {
        "id": "apps",
        "name": "Applications & Runtimes",
        "description": "Portable tools, SDKs, editors, CLIs, and runtimes",
        "env_var": "DRIVE_APPS",
        "preferred_drive": "A:",
        "fallback_drive": "C:",
        "target_subpath": "Apps",
    },
    {
        "id": "games",
        "name": "Games & Libraries",
        "description": "Steam libraries, Playnite, emulators, and game launchers",
        "env_var": "DRIVE_GAMES",
        "preferred_drive": "J:",
        "fallback_drive": "C:",
        "target_subpath": "Games",
    },
    {
        "id": "data",
        "name": "Files, Models & Documents",
        "description": "User folder redirection (Documents, Downloads), vaults, and LLM models",
        "env_var": "DRIVE_DATA",
        "preferred_drive": "A:",
        "fallback_drive": "C:",
        "target_subpath": "Data",
    },
]


def _normalize_drive_letter(drive: str) -> str:
    """Ensure a drive letter is uppercase and ends with a colon (e.g. 'C:')."""
    clean = drive.upper().strip()
    return clean if clean.endswith(":") else f"{clean}:"


def load_locations(
    config_path: str = LOCATIONS_CONFIG_PATH,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Load storage locations from config_path or fall back to DEFAULT_LOCATIONS."""
    active_logger = log or get_logger()
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
                if isinstance(data, list) and len(data) > 0:
                    return data
        except (OSError, json.JSONDecodeError) as exc:
            active_logger.warning(
                "Failed to load locations config; using defaults",
                path=config_path,
                error=str(exc),
            )
    return [dict(loc) for loc in DEFAULT_LOCATIONS]


def save_locations(
    locations: List[Dict[str, str]],
    config_path: str = LOCATIONS_CONFIG_PATH,
    log: Optional[Logger] = None,
) -> bool:
    """Persist storage locations as UTF-8 JSON to config_path."""
    active_logger = log or get_logger()
    try:
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as handle:
            json.dump(locations, handle, indent=2, ensure_ascii=False)
        return True
    except OSError as exc:
        active_logger.error(
            "Failed to save locations config",
            path=config_path,
            error=str(exc),
        )
        return False


def add_custom_location(
    loc_id: str,
    name: str,
    description: str,
    env_var: str,
    preferred_drive: str = "C:",
    fallback_drive: str = "C:",
    target_subpath: str = "",
    config_path: str = LOCATIONS_CONFIG_PATH,
    log: Optional[Logger] = None,
) -> bool:
    """Create or update a custom drive location entry in config_path."""
    locations = load_locations(config_path, log=log)
    clean_id = loc_id.strip().lower()

    entry = {
        "id": clean_id,
        "name": name,
        "description": description,
        "env_var": env_var.upper(),
        "preferred_drive": _normalize_drive_letter(preferred_drive),
        "fallback_drive": _normalize_drive_letter(fallback_drive),
        "target_subpath": target_subpath,
    }

    # Update existing entry in place when the ID is already registered
    for idx, loc in enumerate(locations):
        if loc.get("id", "").lower() == clean_id:
            locations[idx] = entry
            return save_locations(locations, config_path, log=log)

    locations.append(entry)
    return save_locations(locations, config_path, log=log)


def detect_system_drives() -> List[Dict[str, object]]:
    """Scan mounted Windows drive letters and report free capacity in GB."""
    drives: List[Dict[str, object]] = []
    # Iterate over all 26 Windows drive letters to find mounted volumes
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        drive_path = f"{letter}:\\"
        if os.path.exists(drive_path):
            try:
                # Convert free bytes into gigabytes rounded to 2 decimals
                _total, _used, free = shutil.disk_usage(drive_path)
                free_gb = round(free / (1024**3), 2)
            except OSError:
                free_gb = 0.0
            drives.append({"letter": f"{letter}:", "free_gb": free_gb, "path": drive_path})
    return drives


def select_best_default_drive(
    preferred: str,
    fallback: str = "C:",
    available_drives: Optional[List[Dict[str, object]]] = None,
) -> str:
    """Pick the preferred drive if mounted, else fallback, else C: or first available."""
    if available_drives is None:
        available_drives = detect_system_drives()

    available_letters = {str(d["letter"]).upper() for d in available_drives}

    pref_clean = _normalize_drive_letter(preferred)
    if pref_clean in available_letters:
        return pref_clean

    fall_clean = _normalize_drive_letter(fallback)
    if fall_clean in available_letters:
        return fall_clean

    if "C:" in available_letters:
        return "C:"
    return str(available_drives[0]["letter"]) if available_drives else "C:"


def prompt_all_locations(
    cli_overrides: Optional[Dict[str, str]] = None,
    interactive: bool = True,
    config_path: str = LOCATIONS_CONFIG_PATH,
) -> Dict[str, str]:
    """Resolve target drives for every configured location via CLI, defaults, or TUI."""
    from src.core.tui import tui_select_menu

    locations = load_locations(config_path)
    available_drives = detect_system_drives()
    selected_drives: Dict[str, str] = {}
    overrides = cli_overrides or {}
    total_locs = len(locations)

    for idx, loc in enumerate(locations, 1):
        loc_id = loc["id"]
        loc_name = loc.get("name", loc_id.capitalize())
        loc_desc = loc.get("description", "")
        default_choice = select_best_default_drive(
            loc.get("preferred_drive", "C:"),
            loc.get("fallback_drive", "C:"),
            available_drives,
        )

        # 1. Explicit CLI override takes top precedence
        if loc_id in overrides and overrides[loc_id]:
            selected_drives[loc_id] = _normalize_drive_letter(overrides[loc_id])
            continue

        # 2. Non-interactive runs (CI, dry-run, test mode) select the best default
        if not interactive:
            selected_drives[loc_id] = default_choice
            continue

        # 3. Interactive TUI selection menu
        options = []
        for drive in available_drives:
            letter = str(drive["letter"])
            rec_tag = " * [Recommended]" if letter.upper() == default_choice.upper() else ""
            options.append(
                {
                    "label": f"Drive {letter}{rec_tag}",
                    "badge": letter,
                    "detail": f"Free Space: {drive['free_gb']} GB",
                    "value": letter,
                }
            )

        title = f"DRIVE SELECTION [{idx}/{total_locs}]: {loc_name.upper()}"
        subtitle = f"{loc_desc} (Recommended: {default_choice})"
        selected = tui_select_menu(title, options, subtitle=subtitle)
        selected_drives[loc_id] = selected["value"] if selected else default_choice

    return selected_drives


def export_location_env_vars(
    selected_drives: Dict[str, str],
    config_path: str = LOCATIONS_CONFIG_PATH,
) -> None:
    """Export all configured drive environment variables into os.environ."""
    locations = load_locations(config_path)
    data_subpath = "Data"

    # 1. Export per-location DRIVE_<ID> and TARGET_DRIVE_<ID> variables
    for loc in locations:
        loc_id = loc["id"]
        env_var = loc.get("env_var", f"DRIVE_{loc_id.upper()}")
        chosen_drive = _normalize_drive_letter(
            selected_drives.get(loc_id, loc.get("preferred_drive", "C:"))
        )
        os.environ[env_var] = chosen_drive
        os.environ[f"TARGET_DRIVE_{loc_id.upper()}"] = chosen_drive
        if loc_id == "data" and loc.get("target_subpath"):
            data_subpath = loc["target_subpath"]

    # 2. Export global TARGET_DRIVE pointing to the applications volume
    apps_drive = _normalize_drive_letter(
        selected_drives.get("apps", os.environ.get("DRIVE_APPS", "C:"))
    )
    os.environ["TARGET_DRIVE"] = apps_drive

    # 3. Export unified DOCUMENTS path derived from the data location's target_subpath
    data_drive = _normalize_drive_letter(
        selected_drives.get("data", os.environ.get("DRIVE_DATA", "C:"))
    )
    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    data_root = os.path.join(f"{data_drive}\\", data_subpath)
    target_docs = os.path.join(data_root, "Documents")

    if os.path.exists(target_docs) or data_drive.upper() != "C:" or os.path.exists(data_root):
        os.environ["DOCUMENTS"] = target_docs
    elif not os.environ.get("DOCUMENTS"):
        os.environ["DOCUMENTS"] = os.path.join(user_profile, "Documents")
