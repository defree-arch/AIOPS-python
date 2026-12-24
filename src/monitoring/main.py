# python -m monitoring.main

import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from dotenv import load_dotenv
from pathlib import Path
from typing import Callable, NamedTuple

from monitoring.analytics.engine import Engine
from monitoring.collectors.docker_monitor import collect_docker_metrics
from monitoring.collectors.log_monitor import collect_log_metrics
from monitoring.collectors.process_monitor import collect_process_metrics
from monitoring.collectors.service_monitor import collect_service_metrics
from monitoring.collectors.system_monitor import collect_system_metrics
from monitoring.core.models import Event, Metric
from monitoring.database import repository

DEFAULT_INTERVAL_SECONDS = 10.0
ENV_INTERVAL = "MONITOR_INTERVAL_SECONDS"
CLEANUP_EVERY_CYCLES = 360  # при интервале 10 секунд это раз в час
METRICS_KEEP_DAYS = 7

logger = logging.getLogger(__name__)

Collector = tuple[str, Callable[[], list[Metric]]]


class CycleStats(NamedTuple):
    metrics: int
    created: int
    updated: int
    closed: int


def _interval_from_env() -> float:
    raw = os.environ.get(ENV_INTERVAL)
    if raw is None:
        return DEFAULT_INTERVAL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning("Invalid %s=%r, using %s", ENV_INTERVAL, raw, DEFAULT_INTERVAL_SECONDS)
        return DEFAULT_INTERVAL_SECONDS
    return value if value > 0 else DEFAULT_INTERVAL_SECONDS


def snapshot(name: str, collect: Callable[[], list[Metric]]) -> list[Metric]:
    """Помечает все измерения одного сборщика временем завершения пакета."""
    try:
        metrics = collect()
        ok = bool(metrics)
    except Exception:
        logger.exception("Collector %s failed", name)
        metrics = []
        ok = False
    now = datetime.now(timezone.utc)
    return [
        *(replace(metric, timestamp=now) for metric in metrics),
        Metric(now, "collector", name, "sample_count",
               float(sum(metric.source_type != "collector" for metric in metrics)), "count"),
        Metric(now, "collector", name, "sample_available", float(ok), "bool"),
    ]


def build_collectors(disk_path: str) -> list[Collector]:
    collectors = [
        ("system", lambda: collect_system_metrics(disk_path)),
        ("process", collect_process_metrics),
        ("logs", collect_log_metrics),
        ("docker", lambda: collect_docker_metrics(include_status=True)),
        ("service", collect_service_metrics),
    ]
    return [(name, lambda name=name, collect=collect: snapshot(name, collect))
            for name, collect in collectors]


def collect_all(collectors: list[Collector]) -> list[Metric]:
    metrics: list[Metric] = []
    for name, collect in collectors:
        try:
            metrics.extend(collect())
        except Exception:  # граница плагина: любой сбой коллектора не должен ронять цикл
            logger.exception("Collector %s failed", name)
    return metrics


def _save_one_event(event: Event, db_path: Path | str | None) -> str:
    """Сохраняет событие. Возвращает 'created' или 'updated'."""
    if event.id is not None:
        repository.update_event(event, db_path)
        return "updated"
    try:
        repository.save_event(event, db_path)
        return "created"
    except sqlite3.IntegrityError:
        # в базе уже есть открытое событие с таким ключом: берём его id и обновляем.
        existing = repository.get_open_event(event.dedup_key, db_path)
        if existing is None or existing.id is None:
            raise
        logger.warning("Event %s already open in DB (id=%s), updating it", event.dedup_key, existing.id)
        event.id = existing.id
        repository.update_event(event, db_path)
        return "updated"


def persist_events(events: list[Event], db_path: Path | str | None = None) -> tuple[int, int, int]:
    # Пишет события в базу, возвращает (создано, обновлено, закрыто)
    created = updated = closed = 0
    for event in events:
        try:
            result = _save_one_event(event, db_path)
        except Exception:  # одно сбойное событие не теряетт остальные
            logger.exception("Failed to save event %s", event.dedup_key)
            continue
        if result == "created":
            created += 1
        else:
            updated += 1
        if event.finished_at is not None:
            closed += 1
    return created, updated, closed


def run_cycle(
    engine: Engine,
    collectors: list[Collector],
    db_path: Path | str | None = None,
) -> CycleStats:
    metrics = collect_all(collectors)
    try:
        repository.save_metrics(metrics, db_path)
    except Exception:  # метрики не сохранились, но события всё равно нужно обработать
        logger.exception("Failed to save metrics")
    events = engine.process(metrics)
    created, updated, closed = persist_events(events, db_path)
    return CycleStats(len(metrics), created, updated, closed)


def run(
    collectors: list[Collector],
    interval: float,
    db_path: Path | str | None = None,
    max_cycles: int | None = None,
) -> None:
    """Бесконечный цикл"""
    engine = Engine()
    engine.restore(repository.get_events(limit=None, only_open=True, db_path=db_path))

    cycle = 0
    while max_cycles is None or cycle < max_cycles:
        cycle += 1
        started = time.monotonic()
        try:
            stats = run_cycle(engine, collectors, db_path)
            logger.info(
                "Cycle %d: metrics=%d events created=%d updated=%d closed=%d",
                cycle, stats.metrics, stats.created, stats.updated, stats.closed,
            )
            if cycle % CLEANUP_EVERY_CYCLES == 0:
                deleted = repository.delete_old_metrics(timedelta(days=METRICS_KEEP_DAYS), db_path)
                logger.info("Cleanup: deleted %d old metrics", deleted)
        except Exception:
            logger.exception("Cycle %d failed", cycle)

        if max_cycles is not None and cycle >= max_cycles:
            break
        # время самого прохода вычитаем из паузы
        time.sleep(max(0.0, interval - (time.monotonic() - started)))


def main() -> None:
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    disk_path = str(Path(__file__).resolve().anchor)
    try:
        run(build_collectors(disk_path), _interval_from_env())
    except KeyboardInterrupt:
        logger.info("Stopped by user")


if __name__ == "__main__":
    main()