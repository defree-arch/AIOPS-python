import asyncio
import unittest

from unittest.mock import AsyncMock, patch

from monitoring.scheduler.tasks import report_loop


class TestScheduler(unittest.IsolatedAsyncioTestCase):

    async def test_report_sending(self):
        bot = AsyncMock()

        with (
            patch(
                "monitoring.scheduler.tasks.generate_report",
                return_value="Тестовый отчёт"
            ),
            patch(
                "monitoring.scheduler.tasks.asyncio.sleep",
                side_effect=[None, asyncio.CancelledError()]
            )
        ):
            with self.assertRaises(asyncio.CancelledError):
                await report_loop(bot, {101})

        bot.send_message.assert_awaited_once_with(
            chat_id=101,
            text="Тестовый отчёт"
        )