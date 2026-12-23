"""Power management and sleep-prevention utilities (Keep-Awake).

Keeps the Windows host awake and prevents display timeout during long-running
installation pipelines by invoking kernel32.SetThreadExecutionState.
"""

import sys
from contextlib import contextmanager
from typing import Iterator, Optional

from src.core.logger import Logger, get_logger

# Windows API flags for SetThreadExecutionState
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
ES_AWAYMODE_REQUIRED = 0x00000040


@contextmanager
def keep_awake(log: Optional[Logger] = None) -> Iterator[None]:
    """Prevent Windows system sleep and display off while executing a task.

    Always restores the default power state in the finally block, even if the
    wrapped operation raises an exception. Safely becomes a no-op on non-Windows.
    """
    active_logger = log or get_logger()
    if sys.platform != "win32":
        yield
        return

    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # Request both system and display to remain active until restored
        flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        res = kernel32.SetThreadExecutionState(flags)
        if res != 0:
            active_logger.debug(
                "Keep-Awake enabled: system and display sleep suppressed",
                flags=hex(flags),
            )
    except Exception as exc:
        active_logger.debug("Unable to enable Keep-Awake", error=str(exc))

    try:
        yield
    finally:
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            # Restore standard Windows idle power behavior
            kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            active_logger.debug("Keep-Awake disabled: standard power behavior restored")
        except Exception as exc:
            active_logger.debug("Unable to restore power state", error=str(exc))
