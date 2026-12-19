import logging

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