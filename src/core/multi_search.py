"""Unified multi-repository package search engine (Winget, Chocolatey, Scoop).

Queries supported Windows package managers in priority order and normalizes
their CLI output into a consistent list of package metadata dictionaries.
"""

import shutil
import subprocess
from typing import Dict, List, Optional

from src.core.logger import Logger, get_logger
from src.core.winget_search import search_winget as _winget_query

# Cap results per package manager to keep interactive TUI menus responsive
MAX_RESULTS_PER_SOURCE = 10


def search_winget(
    query: str,
    timeout_sec: int = 10,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Delegate Winget lookup to winget_search and normalize source tag."""
    # Preserve timeout_sec parameter for API compatibility with existing callers
    _ = timeout_sec
    results = _winget_query(query, log=log)
    return [
        {
            "source": "winget",
            "name": item["name"],
            "id": item["id"],
            "version": item["version"],
        }
        for item in results
    ]


def search_choco(
    query: str,
    timeout_sec: int = 8,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Query Chocolatey for packages matching query, with non-exact fallback."""
    active_logger = log or get_logger()
    if not query or not query.strip() or not shutil.which("choco"):
        return []

    clean_query = query.strip()
    exact_cmd = ["choco", "search", clean_query, "--limit", str(MAX_RESULTS_PER_SOURCE), "--exact"]
    try:
        result = subprocess.run(
            exact_cmd,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            encoding="utf-8",
            errors="ignore",
        )
        stdout = result.stdout or ""
        if not stdout.strip() or "0 packages found" in stdout:
            # Fall back to broad Chocolatey search when exact match returns nothing
            broad_cmd = ["choco", "search", clean_query]
            result = subprocess.run(
                broad_cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                encoding="utf-8",
                errors="ignore",
            )
            stdout = result.stdout or ""

        return _parse_choco_lines(stdout.splitlines())
    except (OSError, subprocess.SubprocessError) as exc:
        active_logger.warning("Chocolatey search failed", query=clean_query, error=str(exc))
        return []


def _parse_choco_lines(lines: List[str]) -> List[Dict[str, str]]:
    """Parse Chocolatey CLI search output lines into normalized package dicts."""
    parsed: List[Dict[str, str]] = []
    # Parse each non-header line formatted as "<package_id> <version>"
    for line in lines:
        line_str = line.strip()
        if not line_str or line_str.startswith("Chocolatey") or "packages found" in line_str:
            continue
        parts = line_str.split(" ")
        if len(parts) >= 2:
            # First two whitespace tokens hold package ID and version
            pkg_id = parts[0]
            version = parts[1]
            parsed.append(
                {
                    "source": "choco",
                    "name": pkg_id,
                    "id": pkg_id,
                    "version": version,
                }
            )
            if len(parsed) >= MAX_RESULTS_PER_SOURCE:
                break
    return parsed


def search_scoop(
    query: str,
    timeout_sec: int = 8,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Query Scoop buckets for packages matching query."""
    active_logger = log or get_logger()
    if not query or not query.strip() or not shutil.which("scoop"):
        return []

    clean_query = query.strip()
    try:
        result = subprocess.run(
            ["scoop", "search", clean_query],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            encoding="utf-8",
            errors="ignore",
        )
        return _parse_scoop_lines((result.stdout or "").splitlines())
    except (OSError, subprocess.SubprocessError) as exc:
        active_logger.warning("Scoop search failed", query=clean_query, error=str(exc))
        return []


def _parse_scoop_lines(lines: List[str]) -> List[Dict[str, str]]:
    """Parse Scoop tabular search output after the dashed header divider."""
    parsed: List[Dict[str, str]] = []
    header_found = False

    # Skip banner lines until the dashed column separator appears
    for line in lines:
        if "---" in line:
            header_found = True
            continue
        if not header_found:
            continue
        # Scoop separates columns with two or more spaces
        parts = [part.strip() for part in line.split("  ") if part.strip()]
        if len(parts) >= 2:
            parsed.append(
                {
                    "source": "scoop",
                    "name": parts[0],
                    "id": parts[0],
                    "version": parts[1],
                }
            )
            if len(parsed) >= MAX_RESULTS_PER_SOURCE:
                break
    return parsed


def search_all_repositories(
    query: str,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Search Winget, Chocolatey, and Scoop in priority order and merge results."""
    results: List[Dict[str, str]] = []
    results.extend(search_winget(query, log=log))
    results.extend(search_choco(query, log=log))
    results.extend(search_scoop(query, log=log))
    return results
