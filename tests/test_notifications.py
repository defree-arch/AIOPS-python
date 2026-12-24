import unittest

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from monitoring.ai.analyzer import AnalysisResult

from monitoring.core.models import Event, Severity
from monitoring.bot.notifications import send_event_notification


class TestNotifications(unittest.IsolatedAsyncioTestCase):

    async def test_send_notification(self):
        bot = SimpleNamespace(send_message=AsyncMock())

        event = Event(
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

        with patch("monitoring.bot.notifications.analyze_and_save", new_callable=AsyncMock) as analyze:
            analyze.return_value = AnalysisResult("Проверить процессы", True)
            await send_event_notification(bot, {101, 202}, event)
            analyze.assert_awaited_once_with(event)

        self.assertEqual(bot.send_message.await_count, 2)

        recipients = {
            call.kwargs["chat_id"]
            for call in bot.send_message.await_args_list
        }

        self.assertEqual(recipients, {101, 202})