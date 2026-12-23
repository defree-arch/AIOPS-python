from monitoring.core.models import Metric, Event, Severity

def format_system_metrics(metrics: list[Metric]) -> str:
    if not metrics:
        return "Не удалось получить системные метрики."

    values = {metric.metric: metric for metric in metrics}

    labels = {
        "cpu_percent": "CPU",
        "ram_percent": "Оперативная память",
        "disk_percent": "Диск",
    }

    lines = ["🖥 Состояние системы\n"]

    for key, label in labels.items():
        metric = values.get(key)

        if metric is None:
            lines.append(f"{label}: нет данных")
        else:
            lines.append(
                f"{label}: {metric.value:.1f}{metric.unit}"
            )

    return "\n".join(lines)

def format_events(
    events: list[Event],
    title: str = "Последние события:"
) -> str:
    if not events:
        return "События не обнаружены."

    icons = {
        Severity.INFO: "🔵",
        Severity.WARNING: "🟠",
        Severity.CRITICAL: "🔴",
    }

    lines = [title]

    for event in events:
        icon = icons[event.severity]

        status = (
            "Активно" if event.finished_at is None
            else "Завершено"
        )

        lines.append(
            f"{icon} {event.severity.name} — {event.metric}\n"
            f"Источник: {event.name}\n"
            f"Порог: {event.limit}{event.unit}\n"
            f"Пиковое значение: {event.peak_val}{event.unit}\n"
            f"Статус: {status}"
        )

    return "\n\n".join(lines)