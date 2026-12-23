from datetime import datetime, timedelta, timezone

from monitoring.analytics.engine import Engine
from monitoring.core.models import Event, Metric, Severity

BASE = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
STEP_SECONDS = 10


def make_metric(
    value: float,
    step: int,
    source_type: str = "system",
    name: str = "host",
    metric_name: str = "cpu_percent",
) -> Metric:
    return Metric(
        timestamp=BASE + timedelta(seconds=STEP_SECONDS * step),
        source_type=source_type,
        name=name,
        metric=metric_name,
        value=value,
        unit="%",
    )


def collect_distinct(engine: Engine, batches: list[list[Metric]]) -> list[Event]:
    seen: list[Event] = []
    for batch in batches:
        for event in engine.process(batch):
            if not any(event is s for s in seen):
                seen.append(event)
    return seen


def test_cpu_scenario_gives_single_event():
    engine = Engine()
    values = [50, 90, 90, 90, 97, 97, 50]
    batches = [[make_metric(v, i)] for i, v in enumerate(values)]

    events = collect_distinct(engine, batches)

    assert len(events) == 1
    event = events[0]
    assert event.severity == Severity.CRITICAL
    assert event.peak_val == 97
    assert event.started_at == BASE + timedelta(seconds=STEP_SECONDS)
    assert event.finished_at == BASE + timedelta(seconds=STEP_SECONDS * 6)


def test_short_breach_creates_no_event():
    engine = Engine()
    batches = [[make_metric(v, i)] for i, v in enumerate([50, 90, 50])]
    assert collect_distinct(engine, batches) == []


def test_peak_is_taken_over_whole_series():
    engine = Engine()
    batches = [[make_metric(v, i)] for i, v in enumerate([97, 90, 90])]

    events = collect_distinct(engine, batches)

    assert len(events) == 1
    assert events[0].peak_val == 97
    assert events[0].last_val == 90


def test_restored_event_is_not_closed_by_short_breach():
    engine = Engine()
    event = Event(
        started_at=BASE,
        name="host",
        source_type="system",
        metric="cpu_percent",
        limit=80.0,
        peak_val=85.0,
        last_val=85.0,
        unit="%",
        severity=Severity.WARNING,
        id=1,
    )
    engine.restore([event])

    changed = engine.process([make_metric(85, 0)])

    assert len(changed) == 1 and changed[0] is event
    assert event.finished_at is None


def test_container_down_opens_and_closes_event():
    engine = Engine()
    down = make_metric(1.0, 0, source_type="docker", name="web", metric_name="container_down")
    up = make_metric(0.0, 1, source_type="docker", name="web", metric_name="container_down")

    opened = engine.process([down])
    assert len(opened) == 1
    assert opened[0].severity == Severity.CRITICAL
    assert opened[0].finished_at is None

    closed = engine.process([up])
    assert len(closed) == 1
    assert closed[0].finished_at == up.timestamp


def test_process_event_closes_immediately_when_process_disappears():
    engine = Engine()
    kwargs = dict(source_type="process", metric_name="proc_cpu_percent")
    engine.process([make_metric(96, 0, name="a.exe", **kwargs)])
    created = engine.process([make_metric(96, 1, name="a.exe", **kwargs)])
    assert len(created) == 1
    event = created[0]
    assert event.finished_at is None

    engine.process([make_metric(1, 2, name="b.exe", **kwargs)])

    assert event.finished_at == BASE + timedelta(seconds=STEP_SECONDS * 2)


def test_system_event_closes_only_after_three_missing_batches():
    engine = Engine()
    engine.process([make_metric(97, 0)])
    created = engine.process([make_metric(97, 1)])
    assert len(created) == 1
    event = created[0]

    def ram_batch(step: int) -> list[Metric]:
        return [make_metric(10, step, metric_name="ram_percent")]

    engine.process(ram_batch(2))
    engine.process(ram_batch(3))
    assert event.finished_at is None

    engine.process(ram_batch(4))
    assert event.finished_at is not None


def test_two_disks_produce_independent_events():
    engine = Engine()
    kwargs = dict(source_type="disk", metric_name="disk_percent")

    events = engine.process(
        [make_metric(97, 0, name="C:\\", **kwargs), make_metric(97, 0, name="D:\\", **kwargs)]
    )

    assert len(events) == 2
    assert {e.name for e in events} == {"C:\\", "D:\\"}


def test_new_event_after_closing_has_same_key_and_new_start():
    engine = Engine()
    kwargs = dict(source_type="disk", name="C:\\", metric_name="disk_percent")

    first = engine.process([make_metric(97, 0, **kwargs)])[0]
    engine.process([make_metric(10, 1, **kwargs)])
    second = engine.process([make_metric(97, 2, **kwargs)])[0]

    assert first.finished_at is not None
    assert second is not first
    assert second.dedup_key == first.dedup_key
    assert second.started_at > first.started_at