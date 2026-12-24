import logging
from datetime import datetime, timezone

import docker
import requests

from monitoring.core.models import Metric

SOURCE_TYPE = "docker"

METRIC_CONTAINER_DOWN = "container_down"
METRIC_RESTART_COUNT = "restart_count"
METRIC_CONTAINER_CPU_PERCENT = "container_cpu_percent"
METRIC_CONTAINER_MEMORY_PERCENT = "container_memory_percent"

UNIT_BOOL = "bool"
UNIT_COUNT = "count"
UNIT_PERCENT = "%"

STATUS_RUNNING = "running"

DOCKER_TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)

_READ_ERRORS = (
    docker.errors.DockerException,
    requests.exceptions.RequestException,
)
_PARSE_ERRORS = (KeyError, TypeError, ValueError)

_RawMetric = tuple[str, str, float | None, str]


def _calc_cpu_percent(stats: dict) -> float | None:
    try:
        cpu_stats = stats["cpu_stats"]
        precpu_stats = stats["precpu_stats"]
        cpu_delta = (
            cpu_stats["cpu_usage"]["total_usage"]
            - precpu_stats["cpu_usage"]["total_usage"]
        )
        system_delta = (
            cpu_stats["system_cpu_usage"] - precpu_stats["system_cpu_usage"]
        )
        online_cpus = cpu_stats.get("online_cpus")
        if not online_cpus:
            online_cpus = len(cpu_stats["cpu_usage"]["percpu_usage"])
    except _PARSE_ERRORS:
        return None

    if system_delta <= 0 or not online_cpus:
        return None
    return float(cpu_delta / system_delta * online_cpus * 100.0)


def _calc_memory_percent(stats: dict) -> float | None:
    try:
        memory_stats = stats["memory_stats"]
        usage = memory_stats["usage"]
        limit = memory_stats["limit"]
    except _PARSE_ERRORS:
        return None

    if not limit:
        return None

    details = memory_stats.get("stats") or {}
    cache = details.get("inactive_file")
    if cache is None:
        cache = details.get("cache", 0)

    return float((usage - cache) / limit * 100.0)


def _collect_container(
    container: "docker.models.containers.Container",
    with_stats: bool,
) -> list[_RawMetric]:
    name = container.name.lstrip("/")
    raw: list[_RawMetric] = []

    is_running = container.status == STATUS_RUNNING
    raw.append((name, METRIC_CONTAINER_DOWN, 0.0 if is_running else 1.0, UNIT_BOOL))

    try:
        restart_count = float(container.attrs["RestartCount"])
    except _PARSE_ERRORS as e:
        logger.warning("Failed to read RestartCount of container %s: %s", name, e)
    else:
        raw.append((name, METRIC_RESTART_COUNT, restart_count, UNIT_COUNT))

    if is_running and with_stats:
        try:
            stats = container.stats(stream=False)
        except _READ_ERRORS as e:
            logger.warning("Failed to get stats of container %s: %s", name, e)
        else:
            raw.append(
                (name, METRIC_CONTAINER_CPU_PERCENT, _calc_cpu_percent(stats), UNIT_PERCENT)
            )
            raw.append(
                (
                    name,
                    METRIC_CONTAINER_MEMORY_PERCENT,
                    _calc_memory_percent(stats),
                    UNIT_PERCENT,
                )
            )

    return raw


def collect_docker_metrics(
    max_stats_containers: int = 10, *, include_status: bool = False
) -> list[Metric]:
    # Отдельный источник: служебные метрики не влияют на правила контейнеров.
    def status(available: bool, count: int = 0) -> list[Metric]:
        if not include_status:
            return []
        now = datetime.now(timezone.utc)
        return [
            Metric(now, "collector", "docker", "docker_available", float(available), "bool"),
            Metric(now, "collector", "docker", "docker_container_count", float(count), "count"),
        ]

    try:
        client = docker.from_env(timeout=DOCKER_TIMEOUT_SECONDS)
    except _READ_ERRORS as e:
        logger.warning("Docker is unavailable: %s", e)
        return status(False)

    raw_metrics: list[_RawMetric] = []
    stats_used = 0

    try:
        try:
            containers = client.containers.list(all=True)
        except _READ_ERRORS as e:
            logger.warning("Docker is unavailable: %s", e)
            return status(False)

        for container in containers:
            try:
                container.reload()
                with_stats = (
                    container.status == STATUS_RUNNING
                    and stats_used < max_stats_containers
                )
                if with_stats:
                    stats_used += 1
                raw_metrics.extend(_collect_container(container, with_stats))
            except _READ_ERRORS + _PARSE_ERRORS as e:
                logger.warning(
                    "Failed to process container %s: %s", container.name, e
                )
    finally:
        client.close()

    timestamp = datetime.now(timezone.utc)

    return status(True, len(containers)) + [
        Metric(
            timestamp=timestamp,
            source_type=SOURCE_TYPE,
            name=name,
            metric=metric,
            value=float(value),
            unit=unit,
        )
        for name, metric, value, unit in raw_metrics
        if value is not None
    ]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for item in collect_docker_metrics():
        print(item)