"""
    MONITOR_SERVICES="web=http://localhost:8080,db=tcp://localhost:5432"
"""
# python -m http.server 8080
import http.client
import logging
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

from monitoring.core.models import Metric

SOURCE_TYPE = "service"
METRIC_SERVICE_DOWN = "service_down"  # 1.0 = недоступен, 0.0 = доступен
METRIC_RESPONSE_TIME = "response_time_ms"
UNIT_BOOL = "bool"
UNIT_MS = "ms"

KIND_HTTP = "http"
KIND_TCP = "tcp"

CHECK_TIMEOUT_SECONDS = 3.0
HTTP_ERROR_FROM_STATUS = 400
ENV_SERVICES = "MONITOR_SERVICES"

logger = logging.getLogger(__name__)

# Проверки идут напрямую, без системного прокси.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@dataclass(frozen=True)
class ServiceTarget:
    name: str
    kind: str  # KIND_HTTP или KIND_TCP
    url: str = ""  # для http
    host: str = ""  # для tcp
    port: int = 0  # для tcp


def _safe_port(parsed) -> int | None:
    try:
        return parsed.port
    except ValueError:
        return None


def parse_targets(raw: str) -> list[ServiceTarget]:
    """'web=http://host:8080,db=tcp://host:5432' -> список целей (неверные записи пропускаютс)"""
    targets: list[ServiceTarget] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        name, sep, address = item.partition("=")
        name, address = name.strip(), address.strip()
        if not sep or not name or not address:
            logger.warning("Invalid service entry (expected name=url): %r", item)
            continue

        parsed = urlparse(address)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            targets.append(ServiceTarget(name=name, kind=KIND_HTTP, url=address))
        elif parsed.scheme == "tcp" and parsed.hostname and _safe_port(parsed):
            targets.append(
                ServiceTarget(name=name, kind=KIND_TCP, host=parsed.hostname, port=_safe_port(parsed))
            )
        else:
            logger.warning("Unsupported service address for %s: %r", name, address)
    return targets


def _check_http(target: ServiceTarget) -> tuple[bool, float | None]:
    started = time.perf_counter()
    try:
        with _OPENER.open(target.url, timeout=CHECK_TIMEOUT_SECONDS) as response:
            up = response.status < HTTP_ERROR_FROM_STATUS
    except urllib.error.HTTPError as e:
        logger.warning("Service %s answered with HTTP %s", target.name, e.code)
        e.close()
        return False, None
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        logger.warning("Service %s is unreachable: %s", target.name, e)
        return False, None
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return up, elapsed_ms if up else None


def _check_tcp(target: ServiceTarget) -> tuple[bool, float | None]:
    started = time.perf_counter()
    try:
        with socket.create_connection((target.host, target.port), timeout=CHECK_TIMEOUT_SECONDS):
            pass
    except OSError as e:
        logger.warning("Service %s is unreachable: %s", target.name, e)
        return False, None
    return True, (time.perf_counter() - started) * 1000.0


def collect_service_metrics(targets: list[ServiceTarget] | None = None) -> list[Metric]:
    if targets is None:
        targets = parse_targets(os.environ.get(ENV_SERVICES, ""))

    results: list[tuple[str, bool, float | None]] = []
    for target in targets:
        if target.kind == KIND_HTTP:
            up, elapsed_ms = _check_http(target)
        elif target.kind == KIND_TCP:
            up, elapsed_ms = _check_tcp(target)
        else:
            logger.warning("Unknown check kind for %s: %s", target.name, target.kind)
            continue
        results.append((target.name, up, elapsed_ms))

    timestamp = datetime.now(timezone.utc)
    metrics: list[Metric] = []
    for name, up, elapsed_ms in results:
        metrics.append(
            Metric(
                timestamp=timestamp,
                source_type=SOURCE_TYPE,
                name=name,
                metric=METRIC_SERVICE_DOWN,
                value=0.0 if up else 1.0,
                unit=UNIT_BOOL,
            )
        )
        if up and elapsed_ms is not None:
            metrics.append(
                Metric(
                    timestamp=timestamp,
                    source_type=SOURCE_TYPE,
                    name=name,
                    metric=METRIC_RESPONSE_TIME,
                    value=elapsed_ms,
                    unit=UNIT_MS,
                )
            )
    return metrics


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for item in collect_service_metrics():
        print(item)