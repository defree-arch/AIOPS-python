import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .models import SCHEMA

DB_PATH = Path(os.environ.get("MONITOR_DB_PATH", "monitor.db"))


def init_db(path: Path | str | None = None) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def connect(path: Path | str | None = None):
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()