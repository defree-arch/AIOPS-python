import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .models import SCHEMA

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = Path(os.environ.get("MONITOR_DB_PATH") or PROJECT_ROOT / "data" / "monitor.db")

BUSY_TIMEOUT_S = 30.0  # сколько ждать, если базу держит другой процесс


def init_db(path: Path | str | None = None) -> None:
    """Создаёт папку, файл БД, таблицы и включает WAL. Можно вызывать повторно."""
    with connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")  # сохраняется в файле БД
        conn.executescript(SCHEMA)


@contextmanager
def connect(path: Path | str | None = None):
    """commit при успехе, rollback при ошибке, close всегда."""
    p = Path(path) if path else Path(os.environ.get("MONITOR_DB_PATH") or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=BUSY_TIMEOUT_S)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()