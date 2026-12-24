from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import asyncio
import docker

from monitoring import main
from monitoring.analytics.engine import Engine
from monitoring.bot.formatters import format_docker, format_processes, format_services, format_logs
from monitoring.bot.handlers import docker_handler, processes_handler, services_handler, logs_handler
from monitoring.bot.messages import split_message
from monitoring.bot.notifications import send_event_notification
from monitoring.collectors import docker_monitor
from monitoring.core.models import Metric, Event, Severity
from monitoring.database import repository as repo
from monitoring.ai.analyzer import AnalysisResult, analyze_and_save

NOW = datetime.now(timezone.utc)


def metric(source, name, key, value, unit="%", time=NOW):
    return Metric(time, source, name, key, value, unit)


def marker(name, available=1):
    return metric("collector", name, "sample_available", available, "bool")


def test_docker_down_and_empty_are_distinct(monkeypatch):
    def unavailable(**kwargs):
        raise docker.errors.DockerException("offline")
    monkeypatch.setattr(docker_monitor.docker, "from_env", unavailable)
    unavailable_data = main.snapshot("docker", lambda: docker_monitor.collect_docker_metrics(include_status=True))
    assert "Docker недоступен" in format_docker(unavailable_data)
    client = SimpleNamespace(containers=SimpleNamespace(list=lambda **kwargs: []), close=lambda: None)
    monkeypatch.setattr(docker_monitor.docker, "from_env", lambda **kwargs: client)
    empty_data = main.snapshot("docker", lambda: docker_monitor.collect_docker_metrics(include_status=True))
    assert "Docker доступен" in format_docker(empty_data)
    assert "Контейнеров нет" in format_docker(empty_data)


def test_old_container_hidden_after_failure():
    data = [marker("docker"), metric("collector", "docker", "docker_available", 0, "bool"),
            metric("docker", "old_container", "container_down", 0, "bool", NOW - timedelta(seconds=10))]
    text = format_docker(data)
    assert "Docker недоступен" in text
    assert "old_container" not in text


def test_process_snapshot_ignores_old_process_and_ranks():
    data = [marker("process"), metric("process", "stale", "cpu_percent", 99, time=NOW-timedelta(seconds=10)),
            metric("process", "worker", "cpu_percent", 44), metric("process", "idle", "cpu_percent", 1)]
    text = format_processes(data)
    assert "stale" not in text
    assert text.index("worker") < text.index("idle")


def test_service_status_does_not_show_old_latency():
    data = [marker("service"), metric("service", "web", "service_down", 1, "bool"),
            metric("service", "web", "response_time_ms", 50, "ms", NOW-timedelta(seconds=10))]
    text = format_services(data)
    assert "web: недоступен" in text
    assert "50.0" not in text


def test_logs_zero_counts_are_not_missing():
    data = [marker("logs"), metric("system", "System", "error_count", 0, "count"),
            metric("system", "System", "warning_count", 2, "count")]
    assert "Ошибки: 0" in format_logs(data)
    assert "Предупреждения: 2" in format_logs(data)


def test_snapshot_survives_empty_data(tmp_path):
    db = tmp_path / "test.db"
    repo.save_metrics([metric("service", "old", "service_down", 0, "bool", NOW-timedelta(seconds=10))], db)
    repo.save_metrics(main.snapshot("service", lambda: []), db)
    assert "old: доступен" not in format_services(repo.get_current_metrics(db))


def test_service_down_creates_event():
    events = Engine().process([metric("service", "web", "service_down", 1, "bool")])
    assert len(events) == 1 and events[0].severity == Severity.CRITICAL


def test_new_commands():
    async def check():
        for handler in (docker_handler, processes_handler, services_handler, logs_handler):
            message = SimpleNamespace(answer=AsyncMock())
            with patch("monitoring.bot.handlers.get_current_metrics", return_value=[]):
                await handler(message)
            message.answer.assert_awaited_once()
    asyncio.run(check())


def test_notification_analyzes_once_for_two_recipients():
    async def check():
        event = Event(NOW, "service", "web", "service_down", .5, 1, 1, "bool", Severity.CRITICAL, id=1)
        bot = SimpleNamespace(send_message=AsyncMock())
        with patch("monitoring.bot.notifications.analyze_and_save", new_callable=AsyncMock) as analyze:
            analyze.return_value = AnalysisResult("Проверить сервис", True)
            await send_event_notification(bot, {101, 202}, event)
            analyze.assert_awaited_once_with(event)
        assert bot.send_message.await_count == 2
        assert all("Проверить сервис" in call.kwargs["text"] for call in bot.send_message.await_args_list)
    asyncio.run(check())


def test_analysis_history(tmp_path):
    db = tmp_path / "test.db"
    event = Event(NOW, "service", "web", "service_down", .5, 1, 1, "bool", Severity.CRITICAL)
    repo.save_event(event, db)
    real_save = repo.save_analysis

    async def check():
        with patch("monitoring.ai.analyzer.analyze_event", new_callable=AsyncMock) as analyze:
            analyze.return_value = AnalysisResult("Проверить сервис", True)
            with patch("monitoring.database.repository.save_analysis",
                       side_effect=lambda *args: real_save(*args, db_path=db)):
                result = await analyze_and_save(event)
        assert result.used_ai
    asyncio.run(check())
    assert repo.get_recent_analyses(db_path=db)[0]["text"] == "Проверить сервис"


def test_split_message_unicode():
    text = "😀" * 8000
    parts = split_message(text)
    assert "".join(parts) == text
    assert all(len(p.encode("utf-16-le")) // 2 <= 3500 for p in parts)
