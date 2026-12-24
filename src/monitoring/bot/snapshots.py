"""Чтение последнего пакета сборщика, без устаревших объектов."""
from datetime import datetime, timezone
from monitoring.core.models import Metric


def category(metric: Metric) -> str:
    if metric.source_type == "collector":
        return metric.name
    if metric.source_type == "disk":
        return "system"
    if metric.source_type == "system" and metric.metric in {"error_count", "warning_count"}:
        return "logs"
    return metric.source_type


def latest_snapshot(metrics: list[Metric], name: str) -> tuple[list[Metric], Metric | None]:
    candidates = [m for m in metrics if category(m) == name]
    marker = next((m for m in candidates if m.source_type == "collector"
                   and m.metric == "sample_available"), None)
    if marker is not None:
        return [m for m in candidates if m.timestamp == marker.timestamp
                and m.source_type != "collector"], marker
    # Совместимость с прежними БД: показываем только последний замер
    # каждого типа, не называя его подтверждённым текущим состоянием.
    data = [m for m in candidates if m.source_type != "collector"]
    # Старые process CPU и RAM имеют разные timestamps.
    latest = {key: max(m.timestamp for m in data if m.metric == key)
              for key in {m.metric for m in data}}
    return [m for m in data if m.timestamp == latest[m.metric]], None


def snapshot_note(metrics: list[Metric], marker: Metric | None) -> str:
    stamp = marker.timestamp if marker else max((m.timestamp for m in metrics), default=None)
    if stamp is None:
        return "Нет данных. Проверьте запуск мониторинга."
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    text = f"Последний замер: {stamp.astimezone(timezone.utc):%d.%m %H:%M:%S} UTC"
    if marker is None:
        text += " (старый формат данных; актуальность не подтверждена)"
    elif age > 120:
        text += " (данные старше 2 минут)"
    return text
