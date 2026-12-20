from types import SimpleNamespace

import docker

from monitoring.collectors import docker_monitor

# CPU: (200-100) / (2000-1000) * 2 ядра * 100 = 20.0
# Память: (600 - 100) / 1000 * 100 = 50.0
GOOD_STATS = {
    "cpu_stats": {
        "cpu_usage": {"total_usage": 200},
        "system_cpu_usage": 2000,
        "online_cpus": 2,
    },
    "precpu_stats": {
        "cpu_usage": {"total_usage": 100},
        "system_cpu_usage": 1000,
    },
    "memory_stats": {"usage": 600, "limit": 1000, "stats": {"inactive_file": 100}},
}


def stats_with(**overrides):
    stats = {key: dict(value) for key, value in GOOD_STATS.items()}
    for key, value in overrides.items():
        stats[key] = value
    return stats


class FakeContainer:
    def __init__(
        self,
        name,
        status="running",
        restart_count=0,
        stats=None,
        stats_error=None,
        reload_error=None,
        attrs=None,
    ):
        self.name = name
        self.status = status
        self.attrs = {"RestartCount": restart_count} if attrs is None else attrs
        self._stats = GOOD_STATS if stats is None else stats
        self._stats_error = stats_error
        self._reload_error = reload_error

    def reload(self):
        if self._reload_error:
            raise self._reload_error

    def stats(self, stream=False):
        if self._stats_error:
            raise self._stats_error
        return self._stats


class FakeClient:
    def __init__(self, containers=None, list_error=None):
        self._containers = containers or []
        self._list_error = list_error
        self.closed = False
        self.containers = SimpleNamespace(list=self._list)

    def _list(self, all=False):
        if self._list_error:
            raise self._list_error
        return self._containers

    def close(self):
        self.closed = True


def use_client(monkeypatch, client):
    monkeypatch.setattr(docker_monitor.docker, "from_env", lambda timeout=None: client)


def by_key(metrics):
    return {(m.name, m.metric): m for m in metrics}


def test_docker_unavailable_returns_empty_list(monkeypatch, caplog):
    def broken_from_env(timeout=None):
        raise docker.errors.DockerException("daemon is not running")

    monkeypatch.setattr(docker_monitor.docker, "from_env", broken_from_env)

    with caplog.at_level("WARNING"):
        result = docker_monitor.collect_docker_metrics()

    assert result == []
    assert "Docker is unavailable" in caplog.text


def test_list_failure_returns_empty_list_and_closes_client(monkeypatch):
    client = FakeClient(list_error=docker.errors.DockerException("boom"))
    use_client(monkeypatch, client)

    assert docker_monitor.collect_docker_metrics() == []
    assert client.closed


def test_client_is_closed_after_normal_run(monkeypatch):
    client = FakeClient([FakeContainer("web")])
    use_client(monkeypatch, client)

    docker_monitor.collect_docker_metrics()

    assert client.closed


def test_running_and_exited_containers(monkeypatch):
    client = FakeClient(
        [
            FakeContainer("web", status="running", restart_count=2),
            FakeContainer("old", status="exited", restart_count=5),
        ]
    )
    use_client(monkeypatch, client)

    result = by_key(docker_monitor.collect_docker_metrics())

    assert result[("web", "container_down")].value == 0.0
    assert result[("web", "restart_count")].value == 2.0
    assert result[("web", "container_cpu_percent")].value == 20.0
    assert result[("web", "container_memory_percent")].value == 50.0
    assert result[("old", "container_down")].value == 1.0
    assert result[("old", "restart_count")].value == 5.0
    assert ("old", "container_cpu_percent") not in result
    assert ("old", "container_memory_percent") not in result


def test_metric_fields_and_single_timestamp(monkeypatch):
    use_client(monkeypatch, FakeClient([FakeContainer("web"), FakeContainer("db")]))

    metrics = docker_monitor.collect_docker_metrics()

    assert all(m.source_type == "docker" for m in metrics)
    assert len({m.timestamp for m in metrics}) == 1
    assert metrics[0].timestamp.tzinfo is not None
    units = {m.metric: m.unit for m in metrics}
    assert units == {
        "container_down": "bool",
        "restart_count": "count",
        "container_cpu_percent": "%",
        "container_memory_percent": "%",
    }


def test_leading_slash_is_stripped_from_name(monkeypatch):
    use_client(monkeypatch, FakeClient([FakeContainer("/web")]))

    metrics = docker_monitor.collect_docker_metrics()

    assert {m.name for m in metrics} == {"web"}


def test_stats_failure_skips_only_that_containers_stats(monkeypatch):
    client = FakeClient(
        [
            FakeContainer("bad", stats_error=docker.errors.DockerException("stats failed")),
            FakeContainer("good"),
        ]
    )
    use_client(monkeypatch, client)

    result = by_key(docker_monitor.collect_docker_metrics())

    assert ("bad", "container_down") in result
    assert ("bad", "restart_count") in result
    assert ("bad", "container_cpu_percent") not in result
    assert ("good", "container_cpu_percent") in result


def test_reload_failure_skips_only_that_container(monkeypatch):
    client = FakeClient(
        [
            FakeContainer("gone", reload_error=docker.errors.NotFound("removed")),
            FakeContainer("alive"),
        ]
    )
    use_client(monkeypatch, client)

    result = by_key(docker_monitor.collect_docker_metrics())

    assert {name for name, _ in result} == {"alive"}


def test_zero_system_delta_skips_cpu_but_keeps_memory(monkeypatch):
    stats = stats_with(
        precpu_stats={"cpu_usage": {"total_usage": 100}, "system_cpu_usage": 2000}
    )
    use_client(monkeypatch, FakeClient([FakeContainer("web", stats=stats)]))

    result = by_key(docker_monitor.collect_docker_metrics())

    assert ("web", "container_cpu_percent") not in result
    assert result[("web", "container_memory_percent")].value == 50.0


def test_zero_memory_limit_skips_memory_but_keeps_cpu(monkeypatch):
    stats = stats_with(memory_stats={"usage": 600, "limit": 0, "stats": {}})
    use_client(monkeypatch, FakeClient([FakeContainer("web", stats=stats)]))

    result = by_key(docker_monitor.collect_docker_metrics())

    assert ("web", "container_memory_percent") not in result
    assert result[("web", "container_cpu_percent")].value == 20.0


def test_empty_stats_do_not_crash(monkeypatch):
    use_client(monkeypatch, FakeClient([FakeContainer("fresh", stats={})]))

    result = by_key(docker_monitor.collect_docker_metrics())

    assert ("fresh", "container_down") in result
    assert ("fresh", "container_cpu_percent") not in result
    assert ("fresh", "container_memory_percent") not in result


def test_missing_restart_count_skips_only_that_metric(monkeypatch):
    use_client(monkeypatch, FakeClient([FakeContainer("web", attrs={})]))

    result = by_key(docker_monitor.collect_docker_metrics())

    assert ("web", "restart_count") not in result
    assert ("web", "container_down") in result
    assert ("web", "container_cpu_percent") in result


def test_stats_are_requested_only_for_limited_number_of_running_containers(monkeypatch):
    containers = [FakeContainer(f"c{i}") for i in range(3)]
    use_client(monkeypatch, FakeClient(containers))

    metrics = docker_monitor.collect_docker_metrics(max_stats_containers=1)

    cpu_metrics = [m for m in metrics if m.metric == "container_cpu_percent"]
    assert len(cpu_metrics) == 1
    assert len([m for m in metrics if m.metric == "container_down"]) == 3