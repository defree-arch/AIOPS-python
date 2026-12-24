from types import SimpleNamespace
from unittest.mock import MagicMock

import psutil
import pytest

from monitoring.collectors import process_monitor


def by_metric(metrics):
    return {(m.name, m.metric): m for m in metrics}


def test_memory_returns_metrics_with_expected_fields(monkeypatch):
    processes = [
        SimpleNamespace(info={
            "pid": 100,
            "name": "process_a",
            "memory_percent": 20.0,
        }),
        SimpleNamespace(info={
            "pid": 200,
            "name": "process_b",
            "memory_percent": 40.0,
        }),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    result = process_monitor.collect_process_memory_metrics()

    assert len(result) == 2

    metrics = by_metric(result)

    metric = metrics[("process_a:100", "memory_percent")]

    assert (
        metric.source_type,
        metric.value,
        metric.unit,
    ) == ("process", 20.0, "%")


def test_memory_processes_are_sorted_by_percent(monkeypatch):
    processes = [
        SimpleNamespace(info={
            "pid": 1, "name": "low", "memory_percent": 10.0,
        }),
        SimpleNamespace(info={
            "pid": 2, "name": "high", "memory_percent": 80.0,
        }),
        SimpleNamespace(info={
            "pid": 3, "name": "medium", "memory_percent": 40.0,
        }),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    result = process_monitor.collect_process_memory_metrics()

    assert [m.value for m in result] == [80.0, 40.0, 10.0]


def test_memory_limit_is_respected(monkeypatch):
    processes = [
        SimpleNamespace(info={
            "pid": i, "name": f"process_{i}", "memory_percent": float(i),
        })
        for i in range(1, 6)
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    result = process_monitor.collect_process_memory_metrics(limit=3)

    assert len(result) == 3


def test_memory_skips_process_without_memory_info(monkeypatch):
    processes = [
        SimpleNamespace(info={
            "pid": 1, "name": "valid", "memory_percent": 20.0,
        }),
        SimpleNamespace(info={
            "pid": 2, "name": "invalid", "memory_percent": None,
        }),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    result = process_monitor.collect_process_memory_metrics()

    assert len(result) == 1
    assert result[0].name == "valid:1"


@pytest.mark.parametrize("limit", [0, -1, -10])
def test_memory_invalid_limit_uses_default(monkeypatch, caplog, limit):
    processes = [
        SimpleNamespace(info={
            "pid": i, "name": f"process_{i}", "memory_percent": float(i),
        })
        for i in range(1, 15)
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    with caplog.at_level("WARNING"):
        result = process_monitor.collect_process_memory_metrics(limit)

    assert len(result) == process_monitor.DEFAULT_LIMIT
    assert "Invalid limit" in caplog.text


def test_memory_metrics_share_one_aware_timestamp(monkeypatch):
    processes = [
        SimpleNamespace(info={
            "pid": 1, "name": "test", "memory_percent": 20.0,
        }),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: processes,
    )

    result = process_monitor.collect_process_memory_metrics()

    assert result[0].timestamp.tzinfo is not None


def test_cpu_returns_metrics_with_expected_fields(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [0.0, 50.0]
    process.name.return_value = "test_process"

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 2,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert len(result) == 1
    assert result[0].name == "test_process:100"
    assert result[0].source_type == "process"
    assert result[0].metric == "cpu_percent"
    assert result[0].value == 25.0
    assert result[0].unit == "%"


def test_cpu_divides_value_by_core_count(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [0.0, 80.0]
    process.name.return_value = "test"

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 4,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result[0].value == 20.0


def test_cpu_uses_one_core_if_cpu_count_is_none(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [0.0, 50.0]
    process.name.return_value = "test"

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: None,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result[0].value == 50.0


def test_cpu_skips_system_process(monkeypatch):
    process = MagicMock()
    process.pid = 0

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 2,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result == []
    process.cpu_percent.assert_not_called()


def test_cpu_skips_process_with_access_denied(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [
        psutil.AccessDenied(pid=100),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 2,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result == []


def test_cpu_skips_process_that_disappears(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [
        0.0,
        psutil.NoSuchProcess(pid=100),
    ]

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 2,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result == []


def test_cpu_limit_is_respected(monkeypatch):
    processes = []

    for i in range(1, 6):
        process = MagicMock()
        process.pid = i
        process.cpu_percent.side_effect = [0.0, float(i * 10)]
        process.name.return_value = f"process_{i}"
        processes.append(process)

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: processes,
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 1,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics(limit=2)

    assert len(result) == 2
    assert [m.value for m in result] == [50.0, 40.0]


def test_cpu_waits_for_measurement_window(monkeypatch):
    captured = []

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 1,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: captured.append(seconds),
    )

    process_monitor.collect_process_cpu_metrics()

    assert captured == [process_monitor.CPU_WINDOW_SEC]


def test_cpu_metrics_share_one_aware_timestamp(monkeypatch):
    process = MagicMock()
    process.pid = 100
    process.cpu_percent.side_effect = [0.0, 50.0]
    process.name.return_value = "test"

    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda: [process],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 1,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    result = process_monitor.collect_process_cpu_metrics()

    assert result[0].timestamp.tzinfo is not None


def test_collect_process_metrics_returns_cpu_and_memory(monkeypatch):
    cpu_metric = MagicMock(metric="cpu_percent")
    memory_metric = MagicMock(metric="memory_percent")

    monkeypatch.setattr(
        process_monitor,
        "collect_process_cpu_metrics",
        lambda limit=10: [cpu_metric],
    )
    monkeypatch.setattr(
        process_monitor,
        "collect_process_memory_metrics",
        lambda limit=10: [memory_metric],
    )

    result = process_monitor.collect_process_metrics()

    assert result == [cpu_metric, memory_metric]


def test_empty_process_list_returns_empty_metrics(monkeypatch):
    monkeypatch.setattr(
        process_monitor.psutil,
        "process_iter",
        lambda attrs=None: [],
    )
    monkeypatch.setattr(
        process_monitor.psutil,
        "cpu_count",
        lambda: 1,
    )
    monkeypatch.setattr(
        process_monitor.time,
        "sleep",
        lambda seconds: None,
    )

    assert process_monitor.collect_process_memory_metrics() == []
    assert process_monitor.collect_process_cpu_metrics() == []