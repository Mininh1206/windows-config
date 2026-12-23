"""PyInstaller build script for packaging a standalone configurador.exe binary.

Invokes PyInstaller in single-file console mode with all src submodules bundled,
emitting progress through an injectable ConsoleWriter and structured logger.
"""

import os
import subprocess
import sys
from typing import Optional

# Ensure project root is importable when invoked directly as `python src/build_exe.py`
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.core.console import ConsoleWriter, default_console
from src.core.logger import Logger, get_logger

# Ensure UTF-8 stdout/stderr on Windows CI runners (GitHub Actions)
if sys.platform == "win32":
    try:
        if sys.stdout and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr and hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

BUILD_TIMEOUT_SEC = 600


def build_standalone_exe(
    console: Optional[ConsoleWriter] = None,
    log: Optional[Logger] = None,
) -> bool:
    """Compile src/main.py into dist/configurador.exe using PyInstaller."""
    out = console or default_console()
    active_logger = log or get_logger()

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    main_py = os.path.join(project_root, "src", "main.py")
    dist_dir = os.path.join(project_root, "dist")

    out.write("========================================================================")
    out.write("      STANDALONE BUILDER: Compiling dist/configurador.exe with PyInstaller")
    out.write("========================================================================")

    # Install PyInstaller automatically if missing in the active Python environment
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        out.write("[BUILD] Installing PyInstaller...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "pyinstaller"],
            check=True,
            timeout=BUILD_TIMEOUT_SEC,
        )

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--console",
        "--name",
        "configurador",
        "--paths",
        project_root,
        "--collect-submodules",
        "src",
        main_py,
    ]

    # Run PyInstaller from project root and verify the resulting executable
    out.write(f"[BUILD] Executing: {' '.join(cmd)}")
    active_logger.info("Starting PyInstaller build", command=" ".join(cmd))
    res = subprocess.run(cmd, cwd=project_root, timeout=BUILD_TIMEOUT_SEC)

    if res.returncode == 0:
        exe_path = os.path.join(dist_dir, "configurador.exe")
        if os.path.exists(exe_path):
            size_mb = round(os.path.getsize(exe_path) / (1024 * 1024), 2)
            out.write(f"\n[BUILD SUCCESS] Generated binary: {exe_path} ({size_mb} MB)")
            active_logger.log("Standalone build succeeded", "SUCCESS", exe=exe_path, size_mb=size_mb)
            return True

    out.write("\n[BUILD ERROR] Failed to compile configurador.exe")
    active_logger.error("Standalone build failed", returncode=res.returncode)
    return False


if __name__ == "__main__":
    sys.exit(0 if build_standalone_exe() else 1)
