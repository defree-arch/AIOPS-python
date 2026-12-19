from dataclasses import dataclass
from typing import Optional

from monitoring.core.models import Metric, Severity  
@dataclass(frozen=True)
class Rule:
    metric: str                          # "cpu_percent", "ram_percent", ...
    limit: float                         # превышение = value > limit
    severity: Severity
    min_samples: int = 1                 # сколько замеров подряд
    source_type: Optional[str] = None    # None = любой источник
    name: Optional[str] = None           # None = любое имя

    def matches(self, m: Metric) -> bool:
        return (
            m.metric == self.metric
            and (self.source_type is None or self.source_type == m.source_type)
            and (self.name is None or self.name == m.name)
        )

    def breached(self, value: float) -> bool:
        return value > self.limit


DEFAULT_RULES: list[Rule] = [
    Rule("cpu_percent",  80, Severity.WARNING,  min_samples=3),
    Rule("cpu_percent",  95, Severity.CRITICAL, min_samples=2),
    Rule("proc_cpu_percent",  80, Severity.WARNING,  min_samples=3),
    Rule("proc_cpu_percent",  95, Severity.CRITICAL, min_samples=2),
    Rule("memory_percent", 50, Severity.WARNING, min_samples=3),
    Rule("memory_percent", 75, Severity.CRITICAL, min_samples=2),
    Rule("ram_percent",  85, Severity.WARNING,  min_samples=3),
    Rule("ram_percent",  95, Severity.CRITICAL, min_samples=2),
    Rule("disk_percent", 85, Severity.WARNING,  min_samples=1),
    Rule("disk_percent", 95, Severity.CRITICAL, min_samples=1),
    Rule("error_count", 10, Severity.WARNING, min_samples=1),
    Rule("error_count", 15, Severity.CRITICAL, min_samples=1),
    Rule("warning_count", 20, Severity.WARNING, min_samples=1),
    Rule("warning_count", 30, Severity.CRITICAL, min_samples=1)
]