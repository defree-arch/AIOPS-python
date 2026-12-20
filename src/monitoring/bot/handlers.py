
import asyncio
import logging

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from aiogram import F
from monitoring.bot.formatters import format_system_metrics, format_events
from monitoring.database.repository import get_events, get_current_metrics
from monitoring.ai.analyzer import analyze_event
from monitoring.reports.generator import generate_report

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
        "/events — последние события\n"
        "/analyze — AI-анализ последнего события"
        "\n/report — отчёт за последние 12 часов"
    )


@router.message(Command("status"), F.chat.type == "private")
async def status_handler(message: Message) -> None:
    try:
        metrics = await asyncio.to_thread(get_current_metrics)

        metrics = [
            metric for metric in metrics
            if metric.source_type in {"system", "disk"}
        ]

    except Exception:
        logging.exception("Ошибка получения системных метрик")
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

@router.message(Command("analyze"), F.chat.type == "private")
async def analyze_handler(message: Message) -> None:
    try:
        events = await asyncio.to_thread(get_events, limit=1)
    except Exception:
        logging.exception("Ошибка получения события")
        await message.answer("Не удалось получить событие.")
        return

    if not events:
        await message.answer("Нет событий для анализа.")
        return

    await message.answer("Анализирую последнее событие...")

    result = await analyze_event(events[0])

    await message.answer(result.text[:3900])

@router.message(Command("report"), F.chat.type == "private")
async def report_handler(message: Message) -> None:
    try:
        report = await asyncio.to_thread(generate_report)
    except Exception:
        logging.exception("Ошибка формирования отчёта")
        await message.answer("Не удалось сформировать отчёт.")
        return

    await message.answer(report)