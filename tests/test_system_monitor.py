from types import SimpleNamespace

import psutil
import pytest

from monitoring.collectors import system_monitor

DISK_PATH = "C:\\"


def patch_psutil(monkeypatch, cpu=12.5, ram=40.0, disk=70.0):
    """Подменяет psutil - значение-исключение вызывается как ошибка чтения."""

    def reader(value):
        def read(*args, **kwargs):
            if isinstance(value, Exception):
                raise value
            return value

        return read

    def virtual_memory():
        if isinstance(ram, Exception):
            raise ram
        return SimpleNamespace(percent=ram)

    def disk_usage(path):
        if isinstance(disk, Exception):
            raise disk
        return SimpleNamespace(percent=disk)

    monkeypatch.setattr(system_monitor.psutil, "cpu_percent", reader(cpu))
    monkeypatch.setattr(system_monitor.psutil, "virtual_memory", virtual_memory)
    monkeypatch.setattr(system_monitor.psutil, "disk_usage", disk_usage)


def by_metric(metrics):
    return {m.metric: m for m in metrics}


def test_returns_three_metrics_with_expected_fields(monkeypatch):
    patch_psutil(monkeypatch)

    result = by_metric(system_monitor.collect_system_metrics(DISK_PATH))

    assert set(result) == {"cpu_percent", "ram_percent", "disk_percent"}
    cpu, ram, disk = result["cpu_percent"], result["ram_percent"], result["disk_percent"]
    assert (cpu.source_type, cpu.name, cpu.value, cpu.unit) == ("system", "host", 12.5, "%")
    assert (ram.source_type, ram.name, ram.value, ram.unit) == ("system", "host", 40.0, "%")
    assert (disk.source_type, disk.name, disk.value, disk.unit) == ("disk", DISK_PATH, 70.0, "%")


def test_all_metrics_share_one_aware_timestamp(monkeypatch):
    patch_psutil(monkeypatch)

    metrics = system_monitor.collect_system_metrics(DISK_PATH)

    assert len({m.timestamp for m in metrics}) == 1
    assert metrics[0].timestamp.tzinfo is not None


def test_values_are_floats(monkeypatch):
    patch_psutil(monkeypatch, cpu=10, ram=20, disk=30)

    metrics = system_monitor.collect_system_metrics(DISK_PATH)

    assert all(isinstance(m.value, (int, float)) for m in metrics)


def test_zero_cpu_is_a_real_value_not_a_missing_one(monkeypatch):
    patch_psutil(monkeypatch, cpu=0.0)

    result = by_metric(system_monitor.collect_system_metrics(DISK_PATH))

    assert result["cpu_percent"].value == 0.0


def test_cpu_window_is_passed_to_psutil(monkeypatch):
    patch_psutil(monkeypatch)
    captured = {}

    def fake_cpu_percent(interval=None):
        captured["interval"] = interval
        return 1.0

    monkeypatch.setattr(system_monitor.psutil, "cpu_percent", fake_cpu_percent)

    system_monitor.collect_system_metrics(DISK_PATH)

    assert captured["interval"] == system_monitor.CPU_WINDOW_SEC


def test_unreadable_disk_is_skipped_but_others_returned(monkeypatch, caplog):
    patch_psutil(monkeypatch, disk=FileNotFoundError("no such disk"))

    with caplog.at_level("WARNING"):
        result = by_metric(system_monitor.collect_system_metrics("Z:\\"))

    assert set(result) == {"cpu_percent", "ram_percent"}
    assert "DISK" in caplog.text


def test_cpu_error_skips_only_cpu(monkeypatch, caplog):
    patch_psutil(monkeypatch, cpu=psutil.Error("cpu failed"))

    with caplog.at_level("WARNING"):
        result = by_metric(system_monitor.collect_system_metrics(DISK_PATH))

    assert set(result) == {"ram_percent", "disk_percent"}
    assert "CPU" in caplog.text


def test_ram_error_skips_only_ram(monkeypatch):
    patch_psutil(monkeypatch, ram=psutil.AccessDenied())

    result = by_metric(system_monitor.collect_system_metrics(DISK_PATH))

    assert set(result) == {"cpu_percent", "disk_percent"}


def test_all_reads_failing_returns_empty_list(monkeypatch):
    patch_psutil(
        monkeypatch,
        cpu=psutil.Error("x"),
        ram=psutil.Error("x"),
        disk=OSError("x"),
    )

    assert system_monitor.collect_system_metrics(DISK_PATH) == []


def test_unexpected_error_is_not_swallowed(monkeypatch):
    patch_psutil(monkeypatch, cpu=RuntimeError("bug"))

    with pytest.raises(RuntimeError):
        system_monitor.collect_system_metrics(DISK_PATH)