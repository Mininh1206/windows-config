"""Winget catalog search wrapper for interactive package discovery.

Executes `winget search` with a strict timeout and parses tabular CLI output
into structured dictionaries for the interactive app builder.
"""

import shutil
import subprocess
from typing import Dict, List, Optional

from src.core.logger import Logger, get_logger

# Maximum seconds to wait for a winget search query before aborting
WINGET_SEARCH_TIMEOUT_SECONDS = 15


def search_winget(
    query: str,
    log: Optional[Logger] = None,
) -> List[Dict[str, str]]:
    """Query Winget for packages matching query and return structured metadata."""
    active_logger = log or get_logger()
    if not query or not query.strip():
        return []

    if not shutil.which("winget"):
        active_logger.debug("Winget executable not found in PATH")
        return []

    cmd = ["winget", "search", query.strip(), "--accept-source-agreements"]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=WINGET_SEARCH_TIMEOUT_SECONDS,
            encoding="utf-8",
            errors="ignore",
        )
        if result.returncode != 0:
            active_logger.debug(
                "Winget search returned non-zero exit code",
                query=query,
                returncode=result.returncode,
            )
            return []

        return _parse_winget_table(result.stdout or "")
    except (OSError, subprocess.SubprocessError) as exc:
        active_logger.warning("Winget search failed", query=query, error=str(exc))
        return []


def _parse_winget_table(stdout_text: str) -> List[Dict[str, str]]:
    """Parse Winget's whitespace-delimited search table into package dicts."""
    parsed_results: List[Dict[str, str]] = []
    header_found = False

    for line in stdout_text.splitlines():
        # Winget separates column headers from rows with a dashed divider line
        if "---" in line:
            header_found = True
            continue
        if not header_found:
            continue

        # Columns are separated by two or more spaces
        parts = [part.strip() for part in line.split("  ") if part.strip()]
        if len(parts) >= 2:
            parsed_results.append(
                {
                    "name": parts[0],
                    "id": parts[1],
                    "version": parts[2] if len(parts) > 2 else "Unknown",
                    "source": parts[3] if len(parts) > 3 else "winget",
                }
            )

    return parsed_results
