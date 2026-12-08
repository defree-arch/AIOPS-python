
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from monitoring.bot.handlers import (
    start_handler,
    help_handler,
    status_handler,
)


class TestBotHandlers(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.message = SimpleNamespace(
            answer=AsyncMock()
        )

    async def test_start_handler(self):
        await start_handler(self.message)

        self.message.answer.assert_awaited_once_with(
            "Привет! Я AIOps Monitoring Bot.\n"
            "Используй /help для просмотра команд."
        )

    async def test_help_handler(self):
        await help_handler(self.message)

        self.message.answer.assert_awaited_once_with(
            "Доступные команды:\n"
            "/start — запуск бота\n"
            "/help — список команд\n"
            "/status — состояние системы"
        )

    async def test_status_handler(self):
        await status_handler(self.message)

        self.message.answer.assert_awaited_once_with(
            "Бот работает.\n"
            "Сбор системных метрик пока не подключён."
        )


if __name__ == "__main__":
    unittest.main()
