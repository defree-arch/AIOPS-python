
import asyncio
import logging

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from pathlib import Path
from aiogram import F
from monitoring.collectors.system_monitor import collect_system_metrics
from monitoring.bot.formatters import format_system_metrics, format_events
from monitoring.database.repository import get_events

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
        "/status — состояние системы\n"
        "/events — последние события"
    )


@router.message(Command("status"), F.chat.type == "private")
async def status_handler(message: Message) -> None:
    try:
        metrics = await asyncio.to_thread(
            collect_system_metrics,
            Path.cwd().anchor
        )
    except Exception:
        logging.exception("Ошибка сбора системных метрик")
        await message.answer("Не удалось получить данные системы.")
        return

    await message.answer(format_system_metrics(metrics))

@router.message(Command("events"), F.chat.type == "private")
async def events_handler(message: Message) -> None:
    try:
        events = await asyncio.to_thread(get_events, limit=5)
    except Exception:
        logging.exception("Ошибка получения событий")
        await message.answer("Не удалось получить события.")
        return

    await message.answer(format_events(events))
