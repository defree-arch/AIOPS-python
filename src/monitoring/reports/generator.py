from datetime import datetime, timedelta, timezone
from statistics import fmean

from monitoring.core.models import Severity
from monitoring.bot.formatters import format_processes, format_services, format_logs, format_docker
from monitoring.database.repository import (
    get_current_metrics,
    get_metric_history,
    get_events_in_period,
)


def generate_report(hours: int = 12, db_path=None) -> str:
    until = datetime.now(timezone.utc)
    since = until - timedelta(hours=hours)

    moscow = timezone(timedelta(hours=3))

    lines = [
        f"📊 Отчёт за {hours} часов",
        f"Начало: {since.astimezone(moscow):%d.%m %H:%M}",
        f"Конец: {until.astimezone(moscow):%d.%m %H:%M}",
        "\nСистемные метрики:",
    ]

    labels = {
        "cpu_percent": "CPU",
        "ram_percent": "RAM",
        "disk_percent": "Диск",
    }

    metrics = get_current_metrics(db_path=db_path)

    system_count = 0
    for metric in metrics:
        if metric.source_type not in {"system", "disk"}:
            continue

        if metric.metric not in labels:
            continue

        system_count += 1
        history = get_metric_history(
            metric.source_type,
            metric.name,
            metric.metric,
            since,
            until,
            db_path=db_path
        )

        label = labels[metric.metric]

        if not history:
            lines.append(f"{label}: нет данных за период")
            continue

        values = [item.value for item in history]

        lines.append(
            f"{label}: среднее {fmean(values):.1f}{metric.unit}, "
            f"максимум {max(values):.1f}{metric.unit}"
        )

    if not system_count:
        lines.append("Нет сохранённых метрик" if not metrics else "Нет сохранённых системных метрик")

    lines.append("\nПоследние сохранённые снимки (не средние за период):")
    for formatter in (format_processes, format_services, format_logs, format_docker):
        lines.append(formatter(metrics))
        lines.append("")
    events = get_events_in_period(since, until, db_path=db_path)

    lines.append(f"\nВсего событий за период: {len(events)}")

    for severity in Severity:
        count = sum(
            event.severity == severity
            for event in events
        )

        lines.append(f"{severity.name}: {count}")

    active = sum(
        event.finished_at is None
        or event.finished_at > until
        for event in events
    )

    lines.append(f"Активных на конец периода: {active}")

    return "\n".join(lines)