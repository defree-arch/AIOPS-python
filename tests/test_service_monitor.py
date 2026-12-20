import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from monitoring.collectors.service_monitor import (
    ServiceTarget,
    collect_service_metrics,
    parse_targets,
)


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status = 200 if self.path == "/ok" else 500
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):  # тишина в выводе тестов
        pass


@pytest.fixture
def http_port():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def by_key(metrics):
    return {(m.name, m.metric): m for m in metrics}


def test_http_up_gives_zero_down_and_response_time(http_port):
    target = ServiceTarget(name="web", kind="http", url=f"http://127.0.0.1:{http_port}/ok")

    result = by_key(collect_service_metrics([target]))

    assert result[("web", "service_down")].value == 0.0
    assert result[("web", "response_time_ms")].value >= 0.0


def test_http_error_status_means_down_without_response_time(http_port):
    target = ServiceTarget(name="web", kind="http", url=f"http://127.0.0.1:{http_port}/fail")

    result = by_key(collect_service_metrics([target]))

    assert result[("web", "service_down")].value == 1.0
    assert ("web", "response_time_ms") not in result


def test_tcp_up():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        target = ServiceTarget(name="db", kind="tcp", host="127.0.0.1", port=port)

        result = by_key(collect_service_metrics([target]))

    assert result[("db", "service_down")].value == 0.0


def test_tcp_down():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
    target = ServiceTarget(name="db", kind="tcp", host="127.0.0.1", port=port)

    result = by_key(collect_service_metrics([target]))

    assert result[("db", "service_down")].value == 1.0


def test_one_timestamp_for_whole_poll():
    targets = [
        ServiceTarget(name="a", kind="tcp", host="127.0.0.1", port=1),
        ServiceTarget(name="b", kind="tcp", host="127.0.0.1", port=2),
    ]

    metrics = collect_service_metrics(targets)

    assert len(metrics) >= 2
    assert len({m.timestamp for m in metrics}) == 1
    assert all(m.timestamp.tzinfo is not None for m in metrics)


def test_parse_targets_skips_invalid_entries():
    raw = "web=http://localhost:8080, db=tcp://localhost:5432, broken, bad=ftp://x, noport=tcp://host"

    targets = parse_targets(raw)

    assert [(t.name, t.kind) for t in targets] == [("web", "http"), ("db", "tcp")]
    assert targets[1].port == 5432


def test_no_targets_returns_empty_list(monkeypatch):
    monkeypatch.delenv("MONITOR_SERVICES", raising=False)
    assert collect_service_metrics() == []