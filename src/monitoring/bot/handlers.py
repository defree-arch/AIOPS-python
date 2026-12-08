
from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

router = Router()


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    await message.answer(
        "Привет! Я AIOps Monitoring Bot.\n"
        "Используй /help для просмотра команд."
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "Доступные команды:\n"
        "/start — запуск бота\n"
        "/help — список команд\n"
        "/status — состояние системы"
    )


@router.message(Command("status"))
async def status_handler(message: Message) -> None:
    await message.answer(
        "Бот работает.\n"
        "Сбор системных метрик пока не подключён."
    )
