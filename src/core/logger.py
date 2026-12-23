"""Structured file logging abstraction built on Python's standard logging module.

All logs are written silently to timestamped files in the logs/ directory using
a consistent key=value format so interactive TUI output stays clean while
preserving full auditability for troubleshooting.
"""

import datetime
import logging
import os
from typing import Any, Optional

# Custom numeric level for explicit success milestones between INFO and WARNING
SUCCESS_LEVEL = 25
logging.addLevelName(SUCCESS_LEVEL, "SUCCESS")

_LEVEL_MAP = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "SUCCESS": SUCCESS_LEVEL,
    "WARNING": logging.WARNING,
    "WARN": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def _format_field_value(value: Any) -> str:
    """Format a structured field value safely as a single logfmt token."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    if not text or any(ch.isspace() or ch in '"=' for ch in text):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


class _StructuredFormatter(logging.Formatter):
    """Formats log records as single-line structured key=value audit entries."""

    def format(self, record: logging.LogRecord) -> str:
        # Format timestamp in ISO-like local time for quick chronological scans
        timestamp = datetime.datetime.fromtimestamp(record.created).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        component = getattr(record, "component", "windows_config")
        fields = getattr(record, "structured_fields", {}) or {}

        parts = [
            f"ts={timestamp}",
            f"level={record.levelname}",
            f"component={_format_field_value(component)}",
            f"msg={_format_field_value(record.getMessage())}",
        ]
        for key, val in fields.items():
            parts.append(f"{key}={_format_field_value(val)}")
        return " ".join(parts)


class Logger:
    """Structured logger wrapper with lazy file creation and raw subprocess output."""

    def __init__(
        self,
        log_dir: Optional[str] = None,
        component: str = "windows_config",
    ) -> None:
        if log_dir is None:
            log_dir = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "logs")
            )
        self.log_dir = os.path.abspath(log_dir)
        self.component = component

        timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = os.path.join(
            self.log_dir, f"configurator_{timestamp_str}.log"
        )
        self._handler: Optional[logging.FileHandler] = None

        # Use an isolated logger instance per Logger object to avoid duplicate handlers
        self._logger = logging.getLogger(f"windows_config.{component}.{id(self)}")
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False

    def _ensure_handler(self) -> logging.FileHandler:
        """Create the directory and attach a delayed FileHandler on first write."""
        if self._handler is None:
            os.makedirs(self.log_dir, exist_ok=True)
            handler = logging.FileHandler(self.log_file, encoding="utf-8", delay=True)
            handler.setFormatter(_StructuredFormatter())
            self._logger.addHandler(handler)
            self._handler = handler
        return self._handler

    def log(self, message: str, level: str = "INFO", **fields: Any) -> None:
        """Emit a structured log record at the specified severity level."""
        numeric_level = _LEVEL_MAP.get(str(level).upper(), logging.INFO)
        try:
            self._ensure_handler()
            self._logger.log(
                numeric_level,
                str(message),
                extra={
                    "component": self.component,
                    "structured_fields": fields,
                },
            )
        except OSError:
            # Never crash the installer if the log disk is temporarily read-only
            return

    def debug(self, message: str, **fields: Any) -> None:
        """Emit a DEBUG-level structured log entry."""
        self.log(message, "DEBUG", **fields)

    def info(self, message: str, **fields: Any) -> None:
        """Emit an INFO-level structured log entry."""
        self.log(message, "INFO", **fields)

    def warning(self, message: str, **fields: Any) -> None:
        """Emit a WARNING-level structured log entry."""
        self.log(message, "WARNING", **fields)

    def error(self, message: str, **fields: Any) -> None:
        """Emit an ERROR-level structured log entry."""
        self.log(message, "ERROR", **fields)

    def log_raw(self, raw_text: str) -> None:
        """Append raw subprocess stdout/stderr output directly to the log file."""
        if not raw_text:
            return
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            with open(self.log_file, "a", encoding="utf-8") as handle:
                handle.write(raw_text.rstrip() + "\n")
        except OSError:
            return

    def close(self) -> None:
        """Flush and release the underlying file handler cleanly."""
        if self._handler is not None:
            self._logger.removeHandler(self._handler)
            self._handler.close()
            self._handler = None


def create_logger(
    log_dir: Optional[str] = None,
    component: str = "windows_config",
) -> Logger:
    """Factory function for Dependency Injection of isolated structured loggers."""
    return Logger(log_dir=log_dir, component=component)


_default_logger: Optional[Logger] = None


def get_logger(log_dir: Optional[str] = None) -> Logger:
    """Return the shared default logger for legacy callers not yet using DI."""
    global _default_logger
    if _default_logger is None:
        _default_logger = create_logger(log_dir=log_dir)
    return _default_logger
