"""Regression tests for the Windows prompt, incomplete generation, event presentation."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from monitoring.ai.analyzer import analyze_event, build_event_prompt
from monitoring.ai.ollama_client import OllamaClient, OllamaIncompleteError
from monitoring.bot.formatters import format_events
from monitoring.core.models import Event, Severity


def event(metric="service_down", last=1, closed=False):
    now = datetime.now(timezone.utc)
    return Event(
        started_at=now, source_type="service" if metric == "service_down" else "docker",
        name="test_web", metric=metric, limit=.5, peak_val=1,
        last_val=last, unit="bool", severity=Severity.CRITICAL,
        finished_at=now if closed else None,
    )


def mock_session(test_case, response_data):
    response = SimpleNamespace(raise_for_status=lambda: None,
                               json=AsyncMock(return_value=response_data))
    request = MagicMock()
    request.__aenter__ = AsyncMock(return_value=response)
    request.__aexit__ = AsyncMock(return_value=False)
    session = SimpleNamespace(post=MagicMock(return_value=request))
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=session)
    context.__aexit__ = AsyncMock(return_value=False)
    patcher = patch("monitoring.ai.ollama_client.aiohttp.ClientSession", return_value=context)
    patcher.start()
    test_case.addCleanup(patcher.stop)
    return session


class TestAIPolish(unittest.TestCase):
    def test_windows_prompt_has_metric_semantics(self):
        prompt = build_event_prompt(event())
        assert "Windows 11" in prompt
        assert "PowerShell" in prompt
        assert "1 — сервис недоступен, 0 — доступен" in prompt
        assert "не более 80 слов" in prompt

    def test_completed_response_and_token_limit(self):
        session = mock_session(self, {"response": "  Проверить сервис.  ", "done": True,
                                           "done_reason": "stop"})
        result = asyncio.run(OllamaClient().generate("prompt"))
        assert result == "Проверить сервис."
        assert session.post.call_args.kwargs["json"]["options"]["num_predict"] == 500


    def test_token_limit_response_raises(self):
        mock_session(self, {"response": "НЕЗАКОНЧЕННЫЙ ТЕКСТ", "done": True,
                            "done_reason": "length"})
        with self.assertRaises(OllamaIncompleteError):
            asyncio.run(OllamaClient().generate("prompt"))


    def test_unfinished_response_raises(self):
        mock_session(self, {"response": "НЕЗАКОНЧЕННЫЙ ТЕКСТ", "done": False})
        with self.assertRaises(OllamaIncompleteError):
            asyncio.run(OllamaClient().generate("prompt"))


    def test_incomplete_response_not_sent_as_analysis(self):
        mock_session(self, {"response": "НЕЗАКОНЧЕННЫЙ ТЕКСТ", "done": True,
                                  "done_reason": "length"})
        result = asyncio.run(analyze_event(event()))
        assert not result.used_ai
        assert "AI-анализ не завершён" in result.text
        assert "НЕЗАКОНЧЕННЫЙ ТЕКСТ" not in result.text


    def test_service_event_human_readable(self):
        text = format_events([event()])
        assert "Критическое событие" in text
        assert "Сервис: test_web" in text
        assert "Последнее состояние: недоступен" in text
        assert "Статус: Активно" in text
        assert "bool" not in text and "0.5" not in text


    def test_resolved_service_event_reports_last_state(self):
        text = format_events([event(last=0, closed=True)])
        assert "Последнее состояние: доступен" in text
        assert "Статус: Завершено" in text


    def test_container_event_uses_container_state(self):
        text = format_events([event(metric="container_down")])
        assert "Контейнер: test_web" in text
        assert "Последнее состояние: не работает" in text
        assert "bool" not in text
