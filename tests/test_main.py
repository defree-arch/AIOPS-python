from datetime import datetime, timezone

from monitoring import main as app
from monitoring.analytics.engine import Engine
from monitoring.core.models import Metric
from monitoring.database import repository as repo


def disk_metric(value: float = 97.0) -> Metric:
    return Metric(
        timestamp=datetime.now(timezone.utc),
        source_type="disk",
        name="C:\\",
        metric="disk_percent",
        value=value,
        unit="%",
    )


def test_cycle_creates_then_updates_same_event(tmp_path):
    db = tmp_path / "t.db"
    engine = Engine()
    collectors = [("fake", lambda: [disk_metric()])]

    first = app.run_cycle(engine, collectors, db)
    second = app.run_cycle(engine, collectors, db)

    assert (first.metrics, first.created, first.updated) == (1, 1, 0)
    assert (second.created, second.updated) == (0, 1)
    assert len(repo.get_events(limit=None, db_path=db)) == 1
    assert len(repo.get_latest_metrics(10, db_path=db)) == 2


def test_failing_collector_does_not_stop_cycle(tmp_path):
    db = tmp_path / "t.db"

    def broken() -> list[Metric]:
        raise RuntimeError("boom")

    collectors = [("bad", broken), ("good", lambda: [disk_metric()])]

    stats = app.run_cycle(Engine(), collectors, db)

    assert stats.metrics == 1
    assert stats.created == 1


def test_restart_continues_open_event_instead_of_duplicating(tmp_path):
    db = tmp_path / "t.db"
    collectors = [("fake", lambda: [disk_metric()])]
    app.run_cycle(Engine(), collectors, db)  # событие открыто в базе

    app.run(collectors, interval=0.0, db_path=db, max_cycles=1)  # «перезапуск»

    events = repo.get_events(limit=None, db_path=db)
    assert len(events) == 1
    assert events[0].finished_at is None


def test_closed_event_is_saved_with_finish_time(tmp_path):
    db = tmp_path / "t.db"
    engine = Engine()
    values = iter([97.0, 10.0])
    collectors = [("fake", lambda: [disk_metric(next(values))])]

    app.run_cycle(engine, collectors, db)
    stats = app.run_cycle(engine, collectors, db)

    assert stats.closed == 1
    assert repo.get_events(only_open=True, db_path=db) == []
    assert repo.get_events(db_path=db)[0].finished_at is not None