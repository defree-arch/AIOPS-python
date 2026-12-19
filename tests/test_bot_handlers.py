import unittest

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from monitoring.core.models import Metric
from monitoring.bot.handlers import (
    start_handler,
    help_handler,
    status_handler,
)


class TestBotHandlers(unittest.IsolatedAsyncioTestCase):

    async def test_start_handler(self):
        message = SimpleNamespace(answer=AsyncMock())

        await start_handler(message)

        message.answer.assert_awaited_once()
        answer = message.answer.call_args.args[0]

        self.assertIn("/help", answer)

    async def test_help_handler(self):
        message = SimpleNamespace(answer=AsyncMock())

        await help_handler(message)

        message.answer.assert_awaited_once()
        answer = message.answer.call_args.args[0]

        self.assertIn("/status", answer)

    async def test_status_handler(self):
        message = SimpleNamespace(answer=AsyncMock())
        now = datetime.now(timezone.utc)

        metrics = [
            Metric(now, "system", "host", "cpu_percent", 25.0, "%"),
            Metric(now, "system", "host", "ram_percent", 45.0, "%"),
            Metric(now, "disk", "C:", "disk_percent", 70.0, "%"),
        ]

        with patch(
            "monitoring.bot.handlers.collect_system_metrics",
            return_value=metrics
        ):
            await status_handler(message)

        message.answer.assert_awaited_once()
        answer = message.answer.call_args.args[0]

        self.assertIn("CPU: 25.0%", answer)
        self.assertIn("Оперативная память: 45.0%", answer)
        self.assertIn("Диск: 70.0%", answer)


if __name__ == "__main__":
    unittest.main()