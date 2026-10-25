"""The production log file rolls over when it gets too big or its time is up."""

import logging
import time

import pytest

from plane.utils.logging import SizedTimedRotatingFileHandler


@pytest.mark.unit
class TestLogRotation:
    def record(self, message):
        return logging.LogRecord("plane", logging.INFO, __file__, 1, message, None, None)

    def test_size_and_time(self, tmp_path):
        handler = SizedTimedRotatingFileHandler(str(tmp_path / "plane.log"), maxBytes=50, backupCount=2, delay=True)
        try:
            assert handler.shouldRollover(self.record("short")) == 0
            handler.stream.write("x" * 60)
            assert handler.shouldRollover(self.record("short")) == 1  # too big
            unlimited = SizedTimedRotatingFileHandler(str(tmp_path / "other.log"), delay=True)
            unlimited.rolloverAt = int(time.time()) - 1
            assert unlimited.shouldRollover(self.record("x")) == 1  # its time is up
            unlimited.close()
        finally:
            handler.close()
