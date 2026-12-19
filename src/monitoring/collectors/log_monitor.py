import subprocess
from monitoring.core.models import Metric
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
import logging
import sys

SOURCE_SYSTEM = "system"
LOG_NAME = "System"
ERROR_METRIC = "error_count"
WARNING_METRIC = "warning_count"
UNIT = "count"

DEFAULT_WINDOW_MS = 300000
TIMEOUT = 30
ENCODING_GET = "cp1251"


CRITICAL = 1
ERROR = 2
WARNING = 3

logger = logging.getLogger(__name__)


class LogReadError(Exception):
    pass


def get_raw_events(window_ms) -> str:
    if sys.platform != "win32":
        raise LogReadError("Not support")

    command = [
        "wevtutil",
        "qe",
        LOG_NAME,
        f"/q:*[System[((Level={CRITICAL}) or (Level={ERROR}) or (Level={WARNING})) and TimeCreated[timediff(@SystemTime) <= {window_ms}]]]",
        "/rd:true",
        "/f:xml",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding=ENCODING_GET,
            timeout=TIMEOUT,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        raise LogReadError(f"wevtutil failed: {e}") from e

    if result.returncode == 0:
        return result.stdout
    raise LogReadError(f"wevtutil returncode {result.returncode}: {result.stderr}")


def parse_levels(raw_xml: str) -> list[int]:
    wrapped = "<Events>" + raw_xml + "</Events>"
    try:
        root = ET.fromstring(wrapped)
    except ET.ParseError as e:
        raise LogReadError("xml is wrong") from e

    ns = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}

    levels = []
    skipped = 0

    for event in root.findall("e:Event", ns):
        level_node = event.find("e:System/e:Level", ns)
        if level_node is None or level_node.text is None:
            skipped += 1
            continue
        level_text = level_node.text
        levels.append(int(level_text))

    logger.debug(
        "skipped events: %d", 
        skipped, 
    )

    return levels


def count_levels(levels: list) -> dict:
    return {
        WARNING_METRIC: levels.count(WARNING),
        ERROR_METRIC: levels.count(ERROR) + levels.count(CRITICAL),
    }


def collect_log_metrics(window_ms=DEFAULT_WINDOW_MS) -> list[Metric]:
    if window_ms < 1:
        window_ms = DEFAULT_WINDOW_MS
        logger.warning(
            "Invalid time window. Default time window: %d", DEFAULT_WINDOW_MS
        )
    try:
        events_xml = get_raw_events(window_ms)
        levels = parse_levels(events_xml)
        counts = count_levels(levels)
    except LogReadError as e:
        logger.warning("log read failed: %s", e)
        return []

    timestamp = datetime.now(timezone.utc)

    metrics = []

    metrics.append(
        Metric(
            timestamp=timestamp,
            source_type=SOURCE_SYSTEM,
            name=LOG_NAME,
            metric=WARNING_METRIC,
            value=float(counts[WARNING_METRIC]),
            unit=UNIT,
        )
    )

    metrics.append(
        Metric(
            timestamp=timestamp,
            source_type=SOURCE_SYSTEM,
            name=LOG_NAME,
            metric=ERROR_METRIC,
            value=float(counts[ERROR_METRIC]),
            unit=UNIT,
        )
    )
    return metrics
