from datetime import datetime, timedelta, timezone
from monitoring.core.models import Event, Metric, Severity
from .connection import connect, init_db

_ready: set[str] = set()


def _conn(path=None):
    key = str(path)
    if key not in _ready:  # таблицы создаются при первом обращении
        init_db(path)
        _ready.add(key)
    return connect(path)


def _dt_to_str(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:  # naive считаем UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _str_to_dt(s: str | None) -> datetime | None:
    if s is None:
        return None
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sev_to_int(sev: Severity) -> int:
    return int(sev.value)


def _int_to_sev(n: int) -> Severity:
    return Severity(n)


def _row_to_metric(r) -> Metric:
    return Metric(
        timestamp=_str_to_dt(r["ts"]),
        source_type=r["source_type"],
        name=r["name"],
        metric=r["metric"],
        value=r["value"],
        unit=r["unit"],
    )


def _row_to_event(r) -> Event:
    return Event(
        id=r["id"],
        started_at=_str_to_dt(r["started_at"]),
        finished_at=_str_to_dt(r["finished_at"]),
        source_type=r["source_type"],
        name=r["name"],
        metric=r["metric"],
        limit=r["limit_value"],
        peak_val=r["peak_val"],
        last_val=r["last_val"],
        unit=r["unit"],
        severity=_int_to_sev(r["severity"]),
    )


def _event_params(e: Event) -> tuple:
    return (
        e.source_type, e.name, e.metric, e.limit, e.peak_val, e.last_val, e.unit,
        _sev_to_int(e.severity), _dt_to_str(e.started_at), _dt_to_str(e.finished_at),
    )


def save_metrics(metrics: list[Metric], db_path=None) -> None:
    if not metrics:
        return
    rows = [
        (_dt_to_str(m.timestamp), m.source_type, m.name, m.metric, m.value, m.unit)
        for m in metrics
    ]
    with _conn(db_path) as conn:
        conn.executemany(
            "INSERT INTO metrics (ts, source_type, name, metric, value, unit) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


def get_latest_metrics(n: int, db_path=None) -> list[Metric]:
    """n последних метрик, новые первыми."""
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM metrics ORDER BY ts DESC, id DESC LIMIT ?", (n,)
        ).fetchall()
    return [_row_to_metric(r) for r in rows]


def get_current_metrics(db_path=None) -> list[Metric]:
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM ("
            "  SELECT *, ROW_NUMBER() OVER ("
            "    PARTITION BY source_type, name, metric ORDER BY ts DESC, id DESC"
            "  ) AS rn FROM metrics"
            ") WHERE rn = 1 ORDER BY source_type, name, metric"
        ).fetchall()
    return [_row_to_metric(r) for r in rows]


def get_metric_history(
    source_type: str,
    name: str,
    metric: str,
    since: datetime,
    until: datetime | None = None,
    db_path=None,
) -> list[Metric]:

    sql = (
        "SELECT * FROM metrics WHERE source_type = ? AND name = ? AND metric = ? "
        "AND ts >= ?"
    )
    params: list = [source_type, name, metric, _dt_to_str(since)]
    if until is not None:
        sql += " AND ts <= ?"
        params.append(_dt_to_str(until))
    sql += " ORDER BY ts ASC, id ASC"
    with _conn(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_row_to_metric(r) for r in rows]


def delete_old_metrics(older_than: timedelta, db_path=None) -> int:
    cutoff = _dt_to_str(datetime.now(timezone.utc) - older_than)
    with _conn(db_path) as conn:
        return conn.execute("DELETE FROM metrics WHERE ts < ?", (cutoff,)).rowcount


# ---------- события ----------

def get_latest_event_id(db_path=None) -> int:
    with _conn(db_path) as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(id), 0) FROM events"
        ).fetchone()

    return row[0]


def get_events_after_id(last_id: int, db_path=None) -> list[Event]:
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE id > ? "
            "ORDER BY id ASC LIMIT 100",
            (last_id,)
        ).fetchall()

    return [_row_to_event(row) for row in rows]

def get_events_in_period(
    since: datetime,
    until: datetime,
    db_path=None
) -> list[Event]:

    with _conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM events
            WHERE started_at <= ?
            AND (finished_at IS NULL OR finished_at > ?)
            ORDER BY started_at DESC
            """,
            (_dt_to_str(until), _dt_to_str(since))
        ).fetchall()

    return [_row_to_event(row) for row in rows]

def get_open_event(dedup_key: tuple[str, str, str], db_path=None) -> Event | None:
    """Открытое событие по ключу (source_type, name, metric) = Event.dedup_key."""
    source_type, name, metric = dedup_key
    with _conn(db_path) as conn:
        r = conn.execute(
            "SELECT * FROM events WHERE source_type = ? AND name = ? AND metric = ? "
            "AND finished_at IS NULL ORDER BY id DESC LIMIT 1",
            (source_type, name, metric),
        ).fetchone()
    return _row_to_event(r) if r else None


def save_event(event: Event, db_path=None) -> Event:
    with _conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO events (source_type, name, metric, limit_value, peak_val, "
            "last_val, unit, severity, started_at, finished_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            _event_params(event),
        )
        event.id = cur.lastrowid
    return event


def update_event(event: Event, db_path=None) -> None:
    if event.id is None:
        raise ValueError("update_event: у события нет id (оно не было сохранено)")
    with _conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE events SET source_type=?, name=?, metric=?, limit_value=?, "
            "peak_val=?, last_val=?, unit=?, severity=?, started_at=?, "
            "finished_at=? WHERE id=?",
            _event_params(event) + (event.id,),
        )
        if cur.rowcount == 0:
            raise LookupError(f"update_event: событие id={event.id} не найдено")


def get_events(
    limit: int | None = 100, only_open: bool = False, db_path=None
) -> list[Event]:
    sql = "SELECT * FROM events"
    if only_open:
        sql += " WHERE finished_at IS NULL"
    sql += " ORDER BY started_at DESC, id DESC LIMIT ?"
    with _conn(db_path) as conn:
        rows = conn.execute(sql, (-1 if limit is None else limit,)).fetchall()
    return [_row_to_event(r) for r in rows]


def save_analysis(event_id: int, text: str, used_ai: bool, db_path=None) -> None:
    with _conn(db_path) as conn:
        conn.execute(
            "INSERT INTO event_analyses (event_id, created_at, text, used_ai) VALUES (?, ?, ?, ?)",
            (event_id, _dt_to_str(datetime.now(timezone.utc)), text, int(used_ai)),
        )


def get_recent_analyses(limit: int = 5, db_path=None) -> list[dict]:
    with _conn(db_path) as conn:
        rows = conn.execute(
            "SELECT event_id, created_at, text, used_ai FROM event_analyses "
            "ORDER BY created_at DESC, id DESC LIMIT ?", (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
