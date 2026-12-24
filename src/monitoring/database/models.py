SCHEMA = """
CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,      -- ISO 8601, UTC, микросекунды всегда
    source_type TEXT NOT NULL,
    name        TEXT NOT NULL,
    metric      TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_ts ON metrics (ts DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_key_ts
    ON metrics (source_type, name, metric, ts);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT    NOT NULL,
    name        TEXT    NOT NULL,
    metric      TEXT    NOT NULL,
    limit_value REAL    NOT NULL,
    peak_val    REAL    NOT NULL,
    last_val    REAL    NOT NULL,
    unit        TEXT    NOT NULL,
    severity    INTEGER NOT NULL,
    started_at  TEXT    NOT NULL,   -- ISO 8601, UTC
    finished_at TEXT                -- NULL = событие ещё открыто
);
CREATE TABLE IF NOT EXISTS event_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events(id),
    created_at TEXT NOT NULL,
    text TEXT NOT NULL,
    used_ai INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analysis_created ON event_analyses(created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_events_started ON events (started_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_events_one_open
    ON events (source_type, name, metric)
    WHERE finished_at IS NULL;
"""