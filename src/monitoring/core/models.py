from enum import Enum
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
from typing import Optional


class Severity(int, Enum):
    INFO = 1
    WARNING = 2
    CRITICAL = 3


@dataclass(frozen=True)
class Metric:
    timestamp: datetime
    source_type: str
    name: str
    metric: str
    value: float
    unit: str


@dataclass
class Event:
    started_at: datetime
    source_type: str
    name: str
    metric: str

    limit: float
    peak_val: float
    last_val: float
    unit: str

    severity: Severity
    finished_at: Optional[datetime] = None
    id: Optional[int] = None

    @property
    def duration(self) -> timedelta:  # длительность либо до сих пор
        if self.finished_at is not None:
            return self.finished_at - self.started_at
        else:
            return datetime.now(timezone.utc) - self.started_at  # время москва в бота

    @property
    def dedup_key(self) -> tuple[str, str, str]:  # ключ дедупликации
        return (self.source_type, self.name, self.metric)
