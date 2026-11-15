"""Unit tests for the JSON log formatter."""

import json
import logging

from app.core.logging import JsonFormatter


def _record(**extra: object) -> logging.LogRecord:
    record = logging.LogRecord(
        "app.test", logging.WARNING, __file__, 1, "check %s", ("failed",), None
    )
    record.__dict__.update(extra)
    return record


def test_record_is_one_json_line_with_level_and_message() -> None:
    line = JsonFormatter().format(_record())

    entry = json.loads(line)
    assert "\n" not in line
    assert entry["level"] == "warning"
    assert entry["logger"] == "app.test"
    assert entry["message"] == "check failed"


def test_extra_fields_are_included() -> None:
    entry = json.loads(JsonFormatter().format(_record(reason="timeout")))

    assert entry["reason"] == "timeout"
