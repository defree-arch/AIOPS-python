
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

from monitoring.bot.handlers import router


async def main():
    load_dotenv()

    token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not token:
        raise ValueError("Telegram token not found")

    logging.basicConfig(level=logging.INFO)

    bot = Bot(token=token)
    dp = Dispatcher()

    dp.include_router(router)

    async with bot:
        await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
