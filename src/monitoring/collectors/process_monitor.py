import psutil
import logging
import time
from datetime import datetime, timezone
from monitoring.core.models import Metric

SOURCE_PROCESS = "process"
MEMORY_PERCENT = "memory_percent"
CPU_PERCENT = "cpu_percent"
UNIT = "%"
CPU_WINDOW_SEC = 1
DEFAULT_LIMIT = 10

logger = logging.getLogger(__name__)


def collect_process_memory_metrics(limit=DEFAULT_LIMIT) -> list[Metric]:
    if limit < 1:
        limit = DEFAULT_LIMIT
        logger.warning("Invalid limit. Default limit: %d", DEFAULT_LIMIT)

    process_list = []
    for process in psutil.process_iter(["pid", "name", "memory_percent"]):
        if process.info["memory_percent"] is not None:
            process_list.append(process.info)

    process_list = sorted(
        process_list, key=lambda process: process["memory_percent"], reverse=True
    )

    timestamp = datetime.now(timezone.utc)

    process_metrics = []
    for process in process_list[:limit]:
        process_metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_PROCESS,
                name=f"{process['name']}:{process['pid']}",
                metric=MEMORY_PERCENT,
                value=process["memory_percent"],
                unit=UNIT,
            )
        )
    max_val = len(process_metrics)
    if max_val < limit:
        logger.warning(
            "requested %d, got %d",
            limit,
            max_val,
        )
    return process_metrics


def collect_process_cpu_metrics(limit=DEFAULT_LIMIT) -> list[Metric]:
    if limit < 1:
        limit = DEFAULT_LIMIT
        logger.warning("Invalid limit. Default limit: %d", DEFAULT_LIMIT)
    
    cores = psutil.cpu_count() or 1
    skipped = 0

    process_temp_list = []
    for process in psutil.process_iter():
        if process.pid == 0:
            continue
        try:
            process.cpu_percent(None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            skipped += 1
            continue
        process_temp_list.append(process)

    time.sleep(CPU_WINDOW_SEC)

    process_list = []
    for process in process_temp_list:
        try:
            value = process.cpu_percent(None) / cores
            name = process.name()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            skipped += 1
            continue
        process_list.append({"pid": process.pid, "name": name, "cpu_percent": value})

    process_list = sorted(
        process_list, key=lambda process: process["cpu_percent"], reverse=True
    )

    timestamp = datetime.now(timezone.utc)

    process_metrics = []
    for process in process_list[:limit]:
        process_metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_PROCESS,
                name=f"{process['name']}:{process['pid']}",
                metric=CPU_PERCENT,
                value=process["cpu_percent"],
                unit=UNIT,
            )
        )

    total = len(process_list) + skipped
    returned = len(process_metrics)

    if returned < limit:
        logger.warning(
            "requested %d, got %d",
            limit,
            returned,
        )

    logger.debug(
        "cpu top: skipped %d of %d processes", 
        skipped, 
        total
    )

    return process_metrics

def collect_process_metrics(limit=DEFAULT_LIMIT) -> list[Metric]:
    all_metrics = []
    for metric in collect_process_cpu_metrics(limit):
        all_metrics.append(metric)
    for metric in collect_process_memory_metrics(limit):
        all_metrics.append(metric)
    return all_metrics
