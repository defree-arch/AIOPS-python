from datetime import datetime

from monitoring.core.models import Event, Metric
from .rules import Rule, DEFAULT_RULES

DedupKey = tuple[str, str, str]

# Через сколько пакетов без метрики закрывать событие (1 = сразу).
# остальные source_type берут default_missing_after.
DEFAULT_MISSING_AFTER: dict[str, int] = {"process": 1}


class Engine:
    def __init__(
        self,
        rules: list[Rule] | None = None,
        missing_after: dict[str, int] | None = None,
        default_missing_after: int = 3,
    ):
        self.rules = rules if rules is not None else DEFAULT_RULES
        self.missing_after = missing_after if missing_after is not None else DEFAULT_MISSING_AFTER
        self.default_missing_after = default_missing_after
        self._open: dict[DedupKey, Event] = {}
        self._streaks: dict[tuple[Rule, DedupKey], tuple[int, datetime]] = {}
        self._missed: dict[DedupKey, int] = {}

    def restore(self, events: list[Event]) -> None:
        """При старте: открытые события из БД (finished_at IS NULL)."""
        for e in events:
            if e.finished_at is None:
                self._open[e.dedup_key] = e

    def process(self, metrics: list[Metric]) -> list[Event]:
        if not metrics:
            return []
        now = max(m.timestamp for m in metrics)
        scope = {m.source_type for m in metrics}

        latest: dict[DedupKey, Metric] = {}
        for m in metrics:
            key = (m.source_type, m.name, m.metric)
            cur = latest.get(key)
            if cur is None:
                latest[key] = m
            elif self._is_below(m):
                if m.value < cur.value:
                    latest[key] = m
            elif m.value > cur.value:
                latest[key] = m

        changed: dict[DedupKey, Event] = {}

        for key, m in latest.items():
            self._missed.pop(key, None)
            ev = self._handle(key, m)
            if ev is not None:
                changed[key] = ev

        for key in [k for k in self._open if k[0] in scope and k not in latest]:
            self._missed[key] = self._missed.get(key, 0) + 1
            limit = self.missing_after.get(key[0], self.default_missing_after)
            if self._missed[key] >= limit:
                ev = self._open.pop(key)
                ev.finished_at = now
                self._missed.pop(key, None)
                changed[key] = ev

        for sk in [s for s in self._streaks if s[1][0] in scope and s[1] not in latest]:
            del self._streaks[sk]

        return list(changed.values())

    def _is_below(self, m: Metric) -> bool:
        return any(r.direction == "below" for r in self.rules if r.matches(m))

    def _handle(self, key: DedupKey, m: Metric) -> Event | None:
        active: list[Rule] = []    # превышение есть и серия набралась
        breached: list[Rule] = []  # превышение есть (серия может быть ещё короткой)

        for rule in self.rules:
            if not rule.matches(m):
                continue
            sk = (rule, key)
            if rule.breached(m.value):
                breached.append(rule)
                count, start = self._streaks.get(sk, (0, m.timestamp))
                count += 1
                self._streaks[sk] = (count, start)
                if count >= rule.min_samples and (m.timestamp - start).total_seconds() >= rule.min_seconds:
                    active.append(rule)
            else:
                self._streaks.pop(sk, None)

        event = self._open.get(key)

        if active:
            top = max(active, key=lambda r: r.severity)
            if event is None:
                _, start = self._streaks[(top, key)]
                event = Event(
                    started_at=start, source_type=m.source_type, name=m.name,
                    metric=m.metric, limit=top.limit, peak_val=m.value,
                    last_val=m.value, unit=m.unit, severity=top.severity,
                )
                self._open[key] = event
            else:
                event.last_val = m.value
                event.peak_val = top.worst(event.peak_val, m.value)
                if top.severity > event.severity:
                    event.severity, event.limit = top.severity, top.limit
            return event

        if event is not None:
            event.last_val = m.value
            if breached:
                event.peak_val = breached[0].worst(event.peak_val, m.value)
                return event
            event.finished_at = m.timestamp   # ни одно правило не сработало: норма
            del self._open[key]
            return event

        return None