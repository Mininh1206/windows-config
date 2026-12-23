"""Unit tests for the structured logging abstraction in src/core/logger.py."""

import os
import tempfile
import unittest

from src.core.logger import Logger, create_logger


class TestStructuredLogger(unittest.TestCase):
    """Verify lazy file creation, structured key=value formatting, and raw logs."""

    def test_logger_writes_structured_key_value_entries(self):
        """Structured fields and message text must be serialized cleanly to disk."""
        # Arrange
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = create_logger(log_dir=temp_dir, component="installer")
            try:
                # Lazy creation: no file is created until a message is emitted
                self.assertFalse(os.path.exists(logger.log_file))

                # Act
                logger.info("Package installed", app_id="git", exit_code=0)
                logger.warning("Fallback triggered", app_id="git", reason="winget_failed")
                logger.error("Install failed", app_id="demo", detail="timeout")
                logger.debug("Checking registry", hive="HKLM")
                logger.log("Legacy call supported", "SUCCESS", app_id="legacy")
            finally:
                logger.close()

            # Assert
            self.assertTrue(os.path.exists(logger.log_file))
            with open(logger.log_file, "r", encoding="utf-8") as handle:
                content = handle.read()

            self.assertIn("level=INFO", content)
            self.assertIn("component=installer", content)
            self.assertIn('msg="Package installed"', content)
            self.assertIn("app_id=git", content)
            self.assertIn("exit_code=0", content)
            self.assertIn("level=WARNING", content)
            self.assertIn("level=ERROR", content)
            self.assertIn("level=DEBUG", content)
            self.assertIn("level=SUCCESS", content)

    def test_log_raw_appends_subprocess_output_and_skips_empty_text(self):
        """Raw subprocess output should be persisted verbatim without empty writes."""
        # Arrange
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = Logger(log_dir=temp_dir, component="runner")
            try:
                # Act: empty output must not create a file
                logger.log_raw("")
                self.assertFalse(os.path.exists(logger.log_file))

                # Act: non-empty raw output is written cleanly
                logger.log_raw("line one\nline two\n\n")
            finally:
                logger.close()

            # Assert
            with open(logger.log_file, "r", encoding="utf-8") as handle:
                content = handle.read()
            self.assertEqual(content, "line one\nline two\n")


if __name__ == "__main__":
    unittest.main()
