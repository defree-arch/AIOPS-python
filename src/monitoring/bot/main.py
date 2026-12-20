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


async def main():
    load_dotenv()

    allowed_user_ids = parse_allowed_user_ids(
        os.getenv("ALLOWED_TELEGRAM_USER_IDS")
    )

    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise ValueError("Telegram token not found")

    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=token)
    dp = Dispatcher()

    dp.message.outer_middleware(
        AuthorizationMiddleware(allowed_user_ids)
    )

    dp.include_router(router)

    async with bot:
        watcher = asyncio.create_task(
            watch_events(bot, allowed_user_ids)
        )

        try:
            await dp.start_polling(
                bot,
                close_bot_session=False
            )
        finally:
            watcher.cancel()
            await asyncio.gather(
                watcher,
                return_exceptions=True
            )


if __name__ == "__main__":
    asyncio.run(main())