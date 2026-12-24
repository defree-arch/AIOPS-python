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

    severities = {
        Severity.INFO: "🔵 Информация (INFO)",
        Severity.WARNING: "🟠 Предупреждение (WARNING)",
        Severity.CRITICAL: "🔴 Критическое событие (CRITICAL)",
    }
    labels = {
        "cpu_percent": "Загрузка CPU",
        "ram_percent": "Использование RAM",
        "disk_percent": "Заполненность диска",
        "memory_percent": "Использование RAM процессом",
        "container_cpu_percent": "Загрузка CPU контейнера",
        "container_memory_percent": "Использование RAM контейнером",
        "restart_count": "Перезапуски контейнера",
        "error_count": "Ошибки в системном журнале",
        "warning_count": "Предупреждения в системном журнале",
        "service_down": "Недоступность сервиса",
        "container_down": "Остановка контейнера",
    }

    def number(value: float, unit: str) -> str:
        if unit == "%":
            return f"{value:.1f}%"
        if unit == "count":
            return f"{value:g} шт."
        if unit == "ms":
            return f"{value:.1f} мс"
        return f"{value:g} {unit}".rstrip()

    lines = [title]

    for event in events:
        status = "Активно" if event.finished_at is None else "Завершено"
        header = severities[event.severity]
        label = labels.get(event.metric, event.metric)
        if event.metric == "service_down":
            source = f"Сервис: {event.name}"
            states = {0: "доступен", 1: "недоступен"}
        elif event.metric == "container_down":
            source = f"Контейнер: {event.name}"
            states = {0: "работает", 1: "не работает"}
        else:
            source = f"Источник: {event.name}"
            states = None

        if states is not None:
            measured = states.get(event.last_val, "неизвестно")
            detail = f"Последнее состояние: {measured}"
        else:
            detail = (
                f"Порог: {number(event.limit, event.unit)}\n"
                f"Худшее значение: {number(event.peak_val, event.unit)}\n"
                f"Последнее измерение: {number(event.last_val, event.unit)}"
            )

        lines.append(
            f"{header} — {label}\n"
            f"{source}\n"
            f"{detail}\n"
            f"Статус: {status}"
        )

    return "\n\n".join(lines)


def _group_metrics(metrics: list[Metric]) -> dict[str, dict[str, Metric]]:
    result: dict[str, dict[str, Metric]] = {}
    for metric in metrics:
        result.setdefault(metric.name, {})[metric.metric] = metric
    return result


def format_processes(metrics: list[Metric]) -> str:
    from monitoring.bot.snapshots import latest_snapshot, snapshot_note

    data, marker = latest_snapshot(metrics, "process")
    lines = ["Процессы — последние измерения"]
    for key, label in (("cpu_percent", "CPU"), ("memory_percent", "RAM")):
        top = sorted((m for m in data if m.metric == key),
                     key=lambda m: m.value, reverse=True)[:10]
        lines.append(f"\n{label}:")
        lines.extend(f"{m.name}: {m.value:.1f}%" for m in top)
        if not top:
            lines.append("Нет данных")
    lines.append(snapshot_note(data, marker))
    return "\n".join(lines)


def format_services(metrics: list[Metric]) -> str:
    from monitoring.bot.snapshots import latest_snapshot, snapshot_note

    data, marker = latest_snapshot(metrics, "service")
    lines = ["Сервисы — последняя проверка"]
    for name, values in sorted(_group_metrics(data).items()):
        down = values.get("service_down")
        if down is None:
            lines.append(f"{name}: состояние неизвестно")
        elif down.value == 1:
            lines.append(f"{name}: недоступен")
        else:
            latency = values.get("response_time_ms")
            delay = (f" ({latency.value:.1f} мс)" if latency
                     and latency.timestamp == down.timestamp else "")
            lines.append(f"{name}: доступен{delay}")
    if not data:
        lines.append("Нет результатов проверки. Проверьте MONITOR_SERVICES.")
    lines.append(snapshot_note(data, marker))
    return "\n".join(lines)


def format_logs(metrics: list[Metric]) -> str:
    from monitoring.bot.snapshots import latest_snapshot, snapshot_note

    data, marker = latest_snapshot(metrics, "logs")
    lines = ["Системные логи (окно сбора: последние 5 минут)"]
    for name, values in sorted(_group_metrics(data).items()):
        lines.append(name)
        for key, label in (("error_count", "Ошибки"), ("warning_count", "Предупреждения")):
            metric = values.get(key)
            lines.append(f"{label}: {int(metric.value)}" if metric else f"{label}: нет данных")
    if not data:
        lines.append("Нет результатов чтения логов.")
    lines.append(snapshot_note(data, marker))
    return "\n".join(lines)


def format_docker(metrics: list[Metric]) -> str:
    from monitoring.bot.snapshots import latest_snapshot, snapshot_note

    data, marker = latest_snapshot(metrics, "docker")
    status = next((m for m in metrics if m.source_type == "collector"
                   and m.name == "docker" and m.metric == "docker_available"
                   and (marker is None or m.timestamp == marker.timestamp)), None)
    count = next((m for m in metrics if m.source_type == "collector"
                  and m.name == "docker" and m.metric == "docker_container_count"
                  and status is not None and m.timestamp == status.timestamp), None)
    lines = ["Docker — последняя проверка"]
    if status is None:
        lines.append("Доступность Docker не подтверждена.")
    elif status.value == 0:
        lines.append("Docker недоступен.")
        data = []
    else:
        lines.append("Docker доступен.")
        if count is not None:
            lines.append(f"Контейнеров обнаружено: {int(count.value)}")
            if count.value == 0:
                lines.append("Контейнеров нет.")
    for name, values in sorted(_group_metrics(data).items()):
        down = values.get("container_down")
        state = ("неизвестно" if down is None else "работает" if down.value == 0 else "не работает")
        lines.append(f"\n{name}: {state}")
        for key, label in (("restart_count", "Перезапуски"),
                           ("container_cpu_percent", "CPU"),
                           ("container_memory_percent", "RAM")):
            m = values.get(key)
            if m and (down is None or m.timestamp == down.timestamp):
                if down and down.value != 0 and key != "restart_count":
                    continue
                lines.append(f"{label}: {int(m.value)}" if key == "restart_count"
                             else f"{label}: {m.value:.1f}%")
    lines.append(snapshot_note(data, marker or status))
    return "\n".join(lines)
