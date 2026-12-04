from enum import Enum
from datetime import datetime
from dataclasses import dataclass
from typing import Optional

class Severity(Enum):
    INFO = 1
    WARNING = 2
    CRITICAL = 3

class Metrics:
    date_time: datetime
    source: str
    name: str
    metric: str
    value: float
    unit: str

class Event:
    date_start: datetime
    date_finish: datetime
    source: str
    metric: str
    limit: float
    cur_val: float
    unit: str
    Severity
    