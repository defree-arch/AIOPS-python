SCHEMA = """
CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,      -- ISO 8601, UTC
    source_type TEXT NOT NULL,
    name        TEXT NOT NULL,
    metric      TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_ts ON metrics (ts DESC, id DESC);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT    NOT NULL,
    name        TEXT    NOT NULL,
    metric      TEXT    NOT NULL,
    limit_value REAL    NOT NULL,   -- Event.limit (LIMIT - слово SQL)
    peak_val    REAL    NOT NULL,
    last_val    REAL    NOT NULL,
    unit        TEXT    NOT NULL,
    severity    INTEGER NOT NULL,
    started_at  TEXT    NOT NULL,   -- ISO 8601, UTC
    finished_at TEXT                -- NULL = событие ещё открыто
);
CREATE INDEX IF NOT EXISTS idx_events_dedup
    ON events (source_type, name, metric, finished_at);
CREATE INDEX IF NOT EXISTS idx_events_started ON events (started_at DESC);
"""