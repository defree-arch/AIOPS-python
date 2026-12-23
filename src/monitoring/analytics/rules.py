from dataclasses import dataclass
from typing import Literal, Optional

from monitoring.core.models import Metric, Severity


@dataclass(frozen=True)
class Rule:
    metric: str                                # название метрики, например "cpu_percent"
    limit: float                               # порог
    severity: Severity
    min_samples: int = 1                       # сколько пакетов подряд должно быть нарушение
    min_seconds: float = 0.0                   # сколько секунд оно должно держаться
    direction: Literal["above", "below"] = "above"  # above: value > limit, below: value < limit
    source_type: Optional[str] = None          # None = любой источник
    name: Optional[str] = None                 # None = любое имя

    def matches(self, m: Metric) -> bool:
        return (
            m.metric == self.metric
            and (self.source_type is None or self.source_type == m.source_type)
            and (self.name is None or self.name == m.name)
        )

    def breached(self, value: float) -> bool:
        if self.direction == "below":
            return value < self.limit
        return value > self.limit

    def worst(self, a: float, b: float) -> float:
        """Более тяжёлое из двух значений с учётом направления."""
        return min(a, b) if self.direction == "below" else max(a, b)


DEFAULT_RULES: list[Rule] = [
    # Система
    Rule("cpu_percent", 80, Severity.WARNING, min_samples=3, source_type="system"),
    Rule("cpu_percent", 95, Severity.CRITICAL, min_samples=2, source_type="system"),
    Rule("ram_percent", 85, Severity.WARNING, min_samples=3, source_type="system"),
    Rule("ram_percent", 95, Severity.CRITICAL, min_samples=2, source_type="system"),

    # Диск
    Rule("disk_percent", 85, Severity.WARNING, source_type="disk"),
    Rule("disk_percent", 95, Severity.CRITICAL, source_type="disk"),

    # Процессы
    Rule("proc_cpu_percent", 80, Severity.WARNING, min_samples=3, source_type="process"),
    Rule("proc_cpu_percent", 95, Severity.CRITICAL, min_samples=2, source_type="process"),
    Rule("memory_percent", 50, Severity.WARNING, min_samples=3, source_type="process"),
    Rule("memory_percent", 75, Severity.CRITICAL, min_samples=2, source_type="process"),

    # Логи
    Rule("error_count", 10, Severity.WARNING),
    Rule("error_count", 15, Severity.CRITICAL),
    Rule("warning_count", 20, Severity.WARNING),
    Rule("warning_count", 30, Severity.CRITICAL),

    # Docker
    Rule("container_down", 0.5, Severity.CRITICAL, source_type="docker"),
    Rule("restart_count", 3, Severity.WARNING, source_type="docker"),
    Rule("container_cpu_percent", 80, Severity.WARNING, min_samples=3, source_type="docker"),
    Rule("container_cpu_percent", 95, Severity.CRITICAL, min_samples=2, source_type="docker"),
    Rule("container_memory_percent", 85, Severity.WARNING, min_samples=3, source_type="docker"),
    Rule("container_memory_percent", 95, Severity.CRITICAL, min_samples=2, source_type="docker"),

    # Сервис
    Rule("service_down", 0.5, Severity.CRITICAL, source_type="service"),
]