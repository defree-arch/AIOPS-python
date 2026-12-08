import psutil
import logging
from datetime import datetime, timezone
from monitoring.core.models import Metric

SOURCE_PROCESS = "process"
MEMORY_PERCENT = "memory_percent"
UNIT = "%"
DEFAULT_LIMIT = 10

logger = logging.getLogger(__name__)


def collect_process_metrics(limit=10) -> list[Metric]:
    if limit < 1:
        limit = DEFAULT_LIMIT
        logger.warning("Invalid limit. Default limit: %s", DEFAULT_LIMIT)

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
            "It was not possible to obtain information about %s processes.\nData were obtained on %s processes.",
            limit,
            max_val,
        )
    return process_metrics
