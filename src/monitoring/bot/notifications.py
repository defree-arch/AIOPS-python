import logging
import asyncio

from monitoring.database.repository import (
    get_latest_event_id,
    get_events_after_id,
)

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from monitoring.core.models import Event
from monitoring.bot.formatters import format_events


logger = logging.getLogger(__name__)


async def send_event_notification(
    bot: Bot,
    user_ids: set[int],
    event: Event
) -> None:

    text = format_events([event], title="🚨 Новое событие:")

    for user_id in user_ids:
        try:
            await bot.send_message(
                chat_id=user_id,
                text=text
            )
        except TelegramAPIError:
            logger.exception(
                "Не удалось отправить уведомление пользователю %s",
                user_id
            )

async def watch_events(
    bot: Bot,
    user_ids: set[int],
    interval: int = 5
) -> None:

    last_id = None

    while True:
        try:
            if last_id is None:
                last_id = await asyncio.to_thread(
                    get_latest_event_id
                )

            events = await asyncio.to_thread(
                get_events_after_id,
                last_id
            )

            for event in events:
                if event.id is None:
                    continue

                await send_event_notification(
                    bot,
                    user_ids,
                    event
                )

                last_id = event.id

        except Exception:
            logger.exception("Ошибка проверки новых событий")

        await asyncio.sleep(interval)