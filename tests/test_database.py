import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from monitoring.core.models import Event, Metric, Severity
from monitoring.database import repository as repo

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def db(tmp_path):
    return tmp_path / "test.db"


def make_metric(value: float = 1.0, ts: datetime = NOW, metric: str = "cpu_percent", name: str = "host") -> Metric:
    return Metric(
        timestamp=ts,
        source_type="system",
        name=name,
        metric=metric,
        value=value,
        unit="%",
    )


def make_event(**overrides) -> Event:
    params = dict(
        started_at=NOW,
        name="host",
        source_type="system",
        metric="cpu_percent",
        limit=80.0,
        peak_val=90.0,
        last_val=90.0,
        unit="%",
        severity=Severity.WARNING,
    )
    params.update(overrides)
    return Event(**params)


def test_metrics_roundtrip_keeps_aware_time(db):
    metrics = [make_metric(10.0), make_metric(20.0, metric="ram_percent")]

    repo.save_metrics(metrics, db_path=db)
    loaded = repo.get_latest_metrics(10, db_path=db)

    assert sorted(loaded, key=lambda m: m.metric) == sorted(metrics, key=lambda m: m.metric)
    assert all(m.timestamp.tzinfo is not None for m in loaded)


def test_save_event_sets_id_and_update_closes_it(db):
    event = make_event()
    assert event.id is None

    repo.save_event(event, db_path=db)
    assert event.id is not None
    assert repo.get_open_event(event.dedup_key, db_path=db) is not None

    event.finished_at = NOW + timedelta(minutes=5)
    event.peak_val = 97.0
    repo.update_event(event, db_path=db)

    assert repo.get_open_event(event.dedup_key, db_path=db) is None
    assert repo.get_events(only_open=True, db_path=db) == []
    stored = repo.get_events(db_path=db)[0]
    assert stored.finished_at == NOW + timedelta(minutes=5)
    assert stored.peak_val == 97.0


def test_open_event_is_read_back_with_none_and_enum(db):
    event = make_event(severity=Severity.CRITICAL)
    repo.save_event(event, db_path=db)

    loaded = repo.get_open_event(event.dedup_key, db_path=db)

    assert loaded is not None
    assert loaded.id == event.id
    assert loaded.finished_at is None
    assert isinstance(loaded.severity, Severity)
    assert loaded.severity == Severity.CRITICAL


def test_second_open_event_with_same_key_is_rejected(db):
    repo.save_event(make_event(), db_path=db)
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_event(make_event(), db_path=db)


def test_new_event_allowed_after_previous_closed(db):
    first = repo.save_event(make_event(), db_path=db)
    first.finished_at = NOW + timedelta(minutes=1)
    repo.update_event(first, db_path=db)

    second = repo.save_event(make_event(started_at=NOW + timedelta(minutes=2)), db_path=db)

    assert second.id != first.id
    assert len(repo.get_events(limit=None, db_path=db)) == 2


def test_update_event_without_id_raises(db):
    with pytest.raises(ValueError):
        repo.update_event(make_event(), db_path=db)


def test_get_current_metrics_returns_latest_per_key(db):
    repo.save_metrics(
        [
            make_metric(10.0, ts=NOW),
            make_metric(30.0, ts=NOW + timedelta(seconds=20)),
            make_metric(20.0, ts=NOW + timedelta(seconds=10)),
            make_metric(55.0, metric="ram_percent"),
        ],
        db_path=db,
    )

    current = {m.metric: m.value for m in repo.get_current_metrics(db_path=db)}

    assert current == {"cpu_percent": 30.0, "ram_percent": 55.0}


def test_metric_history_is_sorted_and_filtered(db):
    repo.save_metrics(
        [make_metric(float(i), ts=NOW + timedelta(seconds=i)) for i in (3, 1, 2, 0)],
        db_path=db,
    )

    history = repo.get_metric_history(
        "system", "host", "cpu_percent", since=NOW + timedelta(seconds=1), db_path=db
    )

    assert [m.value for m in history] == [1.0, 2.0, 3.0]


def test_delete_old_metrics_removes_only_old(db):
    now = datetime.now(timezone.utc)
    repo.save_metrics(
        [make_metric(1.0, ts=now - timedelta(days=2)), make_metric(2.0, ts=now)],
        db_path=db,
    )

    deleted = repo.delete_old_metrics(timedelta(days=1), db_path=db)

    assert deleted == 1
    assert [m.value for m in repo.get_latest_metrics(10, db_path=db)] == [2.0]