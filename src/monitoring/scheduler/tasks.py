import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from monitoring.reports.generator import generate_report
from monitoring.bot.messages import split_message


logger = logging.getLogger(__name__)


async def report_loop(
    bot: Bot,
    user_ids: set[int],
    interval_seconds: int = 43200
) -> None:

    if interval_seconds <= 0:
        raise ValueError("Интервал должен быть положительным")

    while True:
        await asyncio.sleep(interval_seconds)

        try:
            report = await asyncio.to_thread(generate_report)
        except Exception:
            logger.exception("Ошибка формирования отчёта")
            continue

        for user_id in user_ids:
            try:
                for part in split_message(report):
                    await bot.send_message(chat_id=user_id, text=part)
            except TelegramAPIError:
                logger.exception(
                    "Ошибка отправки отчёта пользователю %s",
                    user_id
                )