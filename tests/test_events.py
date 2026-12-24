import unittest

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from monitoring.core.models import Event, Severity
from monitoring.database.repository import save_event, get_events
from monitoring.bot.handlers import events_handler
from monitoring.bot.formatters import format_events


class TestEvents(unittest.IsolatedAsyncioTestCase):

    def test_empty_events(self):
        result = format_events([])

        self.assertEqual(result, "События не обнаружены.")

    async def test_events_handler(self):
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"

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

            save_event(event, db_path=db_path)

            message = SimpleNamespace(answer=AsyncMock())

            def get_test_events(limit):
                return get_events(limit=limit, db_path=db_path)

            with patch(
                "monitoring.bot.handlers.get_events",
                side_effect=get_test_events
            ):
                await events_handler(message)

            message.answer.assert_awaited_once()

            answer = message.answer.call_args.args[0]

            self.assertIn("CRITICAL", answer)
            self.assertIn("Загрузка CPU", answer)
            self.assertIn("97.0%", answer)
            self.assertIn("Активно", answer)