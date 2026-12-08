import psutil
import logging
from datetime import datetime, timezone
from monitoring.core.models import Metric

SOURCE_SYSTEM = "system"
HOST = "host"
SOURCE_DISK = "disk"
UNIT = "%"
CPU_PERCENT = "cpu_percent"
RAM_PERCENT = "ram_percent"
DISK_PERCENT = "disk_percent"
CPU_WINDOW_SEC = (
    1  # универсальное значение, ниже - растет разброс между вызовами (1 second)
)
logger = logging.getLogger(__name__)


def log_read_error(metric: str, e: Exception) -> None:
    logger.warning("The %s data could not be read: %s", metric, e)


def collect_system_metrics(path: str) -> list[Metric]:
    try:
        cpu = psutil.cpu_percent(interval=CPU_WINDOW_SEC)
    except psutil.Error as e:
        log_read_error("CPU", e)
        cpu = None

    try:
        ram = psutil.virtual_memory().percent
    except psutil.Error as e:
        log_read_error("RAM", e)
        ram = None

    try:
        disk = psutil.disk_usage(path).percent
    except OSError as e:
        log_read_error("DISK", e)
        disk = None

    timestamp = datetime.now(timezone.utc)

    metrics = []
    
    if cpu is not None:
        metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_SYSTEM,
                name=HOST,
                metric=CPU_PERCENT,
                value=cpu,
                unit=UNIT,
            )
        )
    if ram is not None:
        metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_SYSTEM,
                name=HOST,
                metric=RAM_PERCENT,
                value=ram,
                unit=UNIT,
            )
        )
    if disk is not None:
        metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_DISK,
                name=path,
                metric=DISK_PERCENT,
                value=disk,
                unit=UNIT,
            )
        )
    return metrics
