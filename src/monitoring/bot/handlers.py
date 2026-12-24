
import asyncio
import logging

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from aiogram import F
from monitoring.bot.formatters import (
    format_system_metrics, format_events, format_processes, format_services,
    format_logs, format_docker,
)
from monitoring.bot.snapshots import latest_snapshot, snapshot_note
from monitoring.bot.messages import answer_long
from monitoring.database.repository import get_events, get_current_metrics, get_recent_analyses
from monitoring.ai.analyzer import analyze_and_save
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
        "/processes — нагрузка процессов\n"
        "/services — доступность сервисов\n"
        "/logs — ошибки и предупреждения\n"
        "/docker — состояние Docker\n"
        "/events — последние события\n"
        "/analyze — AI-анализ последнего события\n"
        "/analyses — история AI-анализов"
        "\n/report — отчёт за последние 12 часов"
    )


@router.message(Command("status"), F.chat.type == "private")
async def status_handler(message: Message) -> None:
    try:
        metrics = await asyncio.to_thread(get_current_metrics)

        metrics, marker = latest_snapshot(metrics, "system")

    except Exception:
        logging.exception("Ошибка получения системных метрик")
        await message.answer("Не удалось получить данные системы.")
        return

    await answer_long(message, format_system_metrics(metrics) + "\n" + snapshot_note(metrics, marker))

@router.message(Command("events"), F.chat.type == "private")
async def events_handler(message: Message) -> None:
    try:
        events = await asyncio.to_thread(get_events, limit=5)
    except Exception:
        logging.exception("Ошибка получения событий")
        await message.answer("Не удалось получить события.")
        return

    await answer_long(message, format_events(events))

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

    result = await analyze_and_save(events[0])

    await answer_long(message, result.text)

@router.message(Command("report"), F.chat.type == "private")
async def report_handler(message: Message) -> None:
    try:
        report = await asyncio.to_thread(generate_report)
    except Exception:
        logging.exception("Ошибка формирования отчёта")
        await message.answer("Не удалось сформировать отчёт.")
        return

    await answer_long(message, report)

async def _show_metrics(message: Message, formatter) -> None:
    try:
        metrics = await asyncio.to_thread(get_current_metrics)
        text = formatter(metrics)
    except Exception:
        logging.exception("Ошибка получения метрик")
        await message.answer("Не удалось получить данные.")
        return
    await answer_long(message, text)


@router.message(Command("processes"), F.chat.type == "private")
async def processes_handler(message: Message) -> None:
    await _show_metrics(message, format_processes)


@router.message(Command("services"), F.chat.type == "private")
async def services_handler(message: Message) -> None:
    await _show_metrics(message, format_services)


@router.message(Command("logs"), F.chat.type == "private")
async def logs_handler(message: Message) -> None:
    await _show_metrics(message, format_logs)


@router.message(Command("docker"), F.chat.type == "private")
async def docker_handler(message: Message) -> None:
    await _show_metrics(message, format_docker)


@router.message(Command("analyses"), F.chat.type == "private")
async def analyses_handler(message: Message) -> None:
    try:
        analyses = await asyncio.to_thread(get_recent_analyses, limit=5)
    except Exception:
        logging.exception("Ошибка получения истории")
        await message.answer("Не удалось получить историю AI-анализов.")
        return
    if not analyses:
        await message.answer("История AI-анализов пуста.")
        return
    lines = ["Последние AI-анализы:"]
    for item in analyses:
        source = "AI" if item["used_ai"] else "Без AI"
        lines.append(f'Событие #{item["event_id"]} — {source}\n{item["created_at"]}\n{item["text"]}')
    await answer_long(message, "\n\n".join(lines))
