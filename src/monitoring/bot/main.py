import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

from monitoring.auth.authorization import (
    AuthorizationMiddleware,
    parse_allowed_user_ids,
)
from monitoring.bot.handlers import router
from monitoring.bot.notifications import watch_events
from monitoring.scheduler.tasks import report_loop


async def main():
    load_dotenv()

    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise ValueError("Telegram token not found")

    allowed_user_ids = parse_allowed_user_ids(
        os.getenv("ALLOWED_TELEGRAM_USER_IDS")
    )

    report_interval = int(
        os.getenv("REPORT_INTERVAL_SECONDS", "43200")
    )

    if report_interval <= 0:
        raise ValueError("Интервал отчётов должен быть положительным")

    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=token)
    dp = Dispatcher()

    dp.message.outer_middleware(
        AuthorizationMiddleware(allowed_user_ids)
    )

    dp.include_router(router)

    async with bot:
        tasks = [
            asyncio.create_task(
                watch_events(bot, allowed_user_ids)
            ),
            asyncio.create_task(
                report_loop(
                    bot,
                    allowed_user_ids,
                    report_interval
                )
            ),
        ]

        try:
            await dp.start_polling(
                bot,
                close_bot_session=False
            )
        finally:
            for task in tasks:
                task.cancel()

            await asyncio.gather(
                *tasks,
                return_exceptions=True
            )


if __name__ == "__main__":
    asyncio.run(main())