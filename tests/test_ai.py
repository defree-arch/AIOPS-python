import unittest

from datetime import datetime, timezone
from unittest.mock import AsyncMock

from monitoring.core.models import Event, Severity
from monitoring.ai.analyzer import analyze_event, build_event_prompt
from monitoring.ai.ollama_client import OllamaError


class TestAI(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.event = Event(
            started_at=datetime.now(timezone.utc),
            source_type="system",
            name="host",
            metric="cpu_percent",
            limit=90.0,
            peak_val=97.0,
            last_val=95.0,
            unit="%",
            severity=Severity.CRITICAL,
        )

    def test_build_prompt(self):
        prompt = build_event_prompt(self.event)

        self.assertIn("cpu_percent", prompt)
        self.assertIn("97.0", prompt)
        self.assertIn("CRITICAL", prompt)

    async def test_successful_analysis(self):
        client = AsyncMock()
        client.generate.return_value = "Высокая нагрузка на CPU"

        result = await analyze_event(self.event, client)

        self.assertTrue(result.used_ai)
        self.assertEqual(
            result.text,
            "Высокая нагрузка на CPU"
        )

    async def test_ollama_unavailable(self):
        client = AsyncMock()
        client.generate.side_effect = OllamaError("Connection error")

        result = await analyze_event(self.event, client)

        self.assertFalse(result.used_ai)
        self.assertIn("AI-анализ недоступен", result.text)