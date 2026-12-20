from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from monitoring.collectors.log_monitor import collect_log_metrics


def test_returns_two_metrics_with_expected_fields(monkeypatch):
    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        lambda window_ms: "<Event></Event>",
    )
    monkeypatch.setattr(
        collect_log_metrics,
        "parse_levels",
        lambda raw_xml: [1, 2, 3, 2, 1, 3],
    )

    result = {
        m.metric: m
        for m in collect_log_metrics.collect_log_metrics()
    }

    assert set(result) == {"warning_count", "error_count"}

    warning = result["warning_count"]
    error = result["error_count"]

    assert (warning.source_type, warning.name, warning.value, warning.unit) == (
        "system", "System", 2.0, "count"
    )
    assert (error.source_type, error.name, error.value, error.unit) == (
        "system", "System", 4.0, "count"
    )


def test_all_metrics_share_one_aware_timestamp(monkeypatch):
    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        lambda window_ms: "",
    )
    monkeypatch.setattr(
        collect_log_metrics,
        "parse_levels",
        lambda raw_xml: [],
    )

    metrics = collect_log_metrics.collect_log_metrics()

    assert len({m.timestamp for m in metrics}) == 1
    assert metrics[0].timestamp.tzinfo is not None


def test_default_window_is_used(monkeypatch):
    captured = {}

    def fake_get_raw_events(window_ms):
        captured["window_ms"] = window_ms
        return ""

    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        fake_get_raw_events,
    )
    monkeypatch.setattr(
        collect_log_metrics,
        "parse_levels",
        lambda raw_xml: [],
    )

    collect_log_metrics.collect_log_metrics()

    assert captured["window_ms"] == collect_log_metrics.DEFAULT_WINDOW_MS


@pytest.mark.parametrize("window_ms", [0, -1, -100])
def test_invalid_window_uses_default(monkeypatch, caplog, window_ms):
    captured = {}

    def fake_get_raw_events(value):
        captured["window_ms"] = value
        return ""

    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        fake_get_raw_events,
    )
    monkeypatch.setattr(
        collect_log_metrics,
        "parse_levels",
        lambda raw_xml: [],
    )

    with caplog.at_level("WARNING"):
        collect_log_metrics.collect_log_metrics(window_ms)

    assert captured["window_ms"] == collect_log_metrics.DEFAULT_WINDOW_MS
    assert "Invalid time window" in caplog.text


def test_count_levels_correctly_counts_events():
    levels = [1, 2, 3, 3, 2, 1, 3]

    result = collect_log_metrics.count_levels(levels)

    assert result == {
        "warning_count": 3,
        "error_count": 4,
    }


def test_empty_levels_returns_zero_counts():
    result = collect_log_metrics.count_levels([])

    assert result == {
        "warning_count": 0,
        "error_count": 0,
    }


def test_read_error_returns_empty_list(monkeypatch, caplog):
    def fake_get_raw_events(window_ms):
        raise collect_log_metrics.LogReadError("read failed")

    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        fake_get_raw_events,
    )

    with caplog.at_level("WARNING"):
        result = collect_log_metrics.collect_log_metrics()

    assert result == []
    assert "log read failed" in caplog.text


def test_parse_error_returns_empty_list(monkeypatch):
    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        lambda window_ms: "<invalid",
    )

    result = collect_log_metrics.collect_log_metrics()

    assert result == []


def test_unexpected_error_is_not_swallowed(monkeypatch):
    def fake_get_raw_events(window_ms):
        raise RuntimeError("unexpected bug")

    monkeypatch.setattr(
        collect_log_metrics,
        "get_raw_events",
        fake_get_raw_events,
    )

    with pytest.raises(RuntimeError):
        collect_log_metrics.collect_log_metrics()


def test_parse_levels_extracts_event_levels():
    raw_xml = """
    <Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
        <System>
            <Level>1</Level>
        </System>
    </Event>
    <Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
        <System>
            <Level>2</Level>
        </System>
    </Event>
    <Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
        <System>
            <Level>3</Level>
        </System>
    </Event>
    """

    result = collect_log_metrics.parse_levels(raw_xml)

    assert result == [1, 2, 3]


def test_parse_levels_skips_events_without_level(caplog):
    raw_xml = """
    <Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
        <System></System>
    </Event>
    """

    with caplog.at_level("DEBUG"):
        result = collect_log_metrics.parse_levels(raw_xml)

    assert result == []
    assert "skipped events: 1" in caplog.text


def test_parse_levels_invalid_xml_raises_log_read_error():
    with pytest.raises(collect_log_metrics.LogReadError):
        collect_log_metrics.parse_levels("<invalid")


def test_unsupported_platform_raises_log_read_error(monkeypatch):
    monkeypatch.setattr(collect_log_metrics.sys, "platform", "linux")

    with pytest.raises(collect_log_metrics.LogReadError):
        collect_log_metrics.get_raw_events(
            collect_log_metrics.DEFAULT_WINDOW_MS
        )


def test_wevtutil_error_raises_log_read_error(monkeypatch):
    fake_result = type(
        "Result",
        (),
        {
            "returncode": 1,
            "stdout": "",
            "stderr": "Access denied",
        },
    )()

    monkeypatch.setattr(
        collect_log_metrics.subprocess,
        "run",
        lambda *args, **kwargs: fake_result,
    )
    monkeypatch.setattr(collect_log_metrics.sys, "platform", "win32")

    with pytest.raises(collect_log_metrics.LogReadError):
        collect_log_metrics.get_raw_events(
            collect_log_metrics.DEFAULT_WINDOW_MS
        )


def test_wevtutil_timeout_raises_log_read_error(monkeypatch):
    def fake_run(*args, **kwargs):
        raise collect_log_metrics.subprocess.TimeoutExpired(
            cmd="wevtutil",
            timeout=collect_log_metrics.TIMEOUT,
        )

    monkeypatch.setattr(
        collect_log_metrics.subprocess,
        "run",
        fake_run,
    )
    monkeypatch.setattr(collect_log_metrics.sys, "platform", "win32")

    with pytest.raises(collect_log_metrics.LogReadError):
        collect_log_metrics.get_raw_events(
            collect_log_metrics.DEFAULT_WINDOW_MS
        )