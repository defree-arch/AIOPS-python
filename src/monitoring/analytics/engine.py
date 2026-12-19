"""Движок аналитики: превращает пакеты метрик в события."""

from datetime import datetime

from monitoring.core.models import Event, Metric

from .rules import DEFAULT_RULES, Rule

DedupKey = tuple[str, str, str]


DEFAULT_MISSING_AFTER: dict[str, int] = {"process": 1, "docker": 1}


class Engine:
    def __init__(
        self,
        rules: list[Rule] | None = None,
        missing_after: dict[str, int] | None = None,
        default_missing_after: int = 3,
    ):
        self.rules = rules if rules is not None else DEFAULT_RULES
        self.missing_after = (
            missing_after if missing_after is not None else DEFAULT_MISSING_AFTER
        )
        self.default_missing_after = default_missing_after
        self._open: dict[DedupKey, Event] = {}
        # (правило, ключ) -> (замеров подряд, время начала серии, худшее значение серии)
        self._streaks: dict[tuple[Rule, DedupKey], tuple[int, datetime, float]] = {}
        self._missed: dict[DedupKey, int] = {}  # пакетов подряд без метрики

    def restore(self, events: list[Event]) -> None:
        """При старте: открытые события из БД (finished_at IS NULL)."""
        for e in events:
            if e.finished_at is None:
                self._open[e.dedup_key] = e

    def process(self, metrics: list[Metric]) -> list[Event]:
        if not metrics:
            return []
        now = max(m.timestamp for m in metrics)
        scope = {m.source_type for m in metrics}  # источники, чей пакет пришёл

        # одна метрика на ключ за пакет: худшая с учётом направления правил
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

        # открытые события из наших источников, чьей метрики нет в пакете
        for key in [k for k in self._open if k[0] in scope and k not in latest]:
            self._missed[key] = self._missed.get(key, 0) + 1
            limit = self.missing_after.get(key[0], self.default_missing_after)
            if self._missed[key] >= limit:
                ev = self._open.pop(key)
                ev.finished_at = now
                self._missed.pop(key, None)
                changed[key] = ev

        # серии пропавших ключей сбрасываем
        for sk in [s for s in self._streaks if s[1][0] in scope and s[1] not in latest]:
            del self._streaks[sk]

        return list(changed.values())

    def _is_below(self, m: Metric) -> bool:
        return any(r.direction == "below" for r in self.rules if r.matches(m))

    def _handle(self, key: DedupKey, m: Metric) -> Event | None:
        active: list[Rule] = []    # нарушение есть и серия набралась
        breached: list[Rule] = []  # нарушение есть (серия может быть ещё короткой)

        for rule in self.rules:
            if not rule.matches(m):
                continue
            sk = (rule, key)
            if rule.breached(m.value):
                breached.append(rule)
                count, start, worst = self._streaks.get(
                    sk, (0, m.timestamp, m.value)
                )
                count += 1
                worst = rule.worst(worst, m.value)
                self._streaks[sk] = (count, start, worst)
                held = (m.timestamp - start).total_seconds()
                if count >= rule.min_samples and held >= rule.min_seconds:
                    active.append(rule)
            else:
                self._streaks.pop(sk, None)

        event = self._open.get(key)

        if active:
            top = max(active, key=lambda r: r.severity)
            if event is None:
                _, start, worst = self._streaks[(top, key)]
                event = Event(
                    started_at=start,
                    source_type=m.source_type,
                    name=m.name,
                    metric=m.metric,
                    limit=top.limit,
                    peak_val=worst,  # пик за всю серию
                    last_val=m.value,
                    unit=m.unit,
                    severity=top.severity,
                )
                self._open[key] = event
            else:
                event.last_val = m.value
                event.peak_val = top.worst(event.peak_val, m.value)
                if top.severity > event.severity:  # эскалация
                    event.severity, event.limit = top.severity, top.limit
            return event

        if event is not None:
            event.last_val = m.value
            if breached:
                # нарушение есть, но серия ещё не набралась
                event.peak_val = breached[0].worst(event.peak_val, m.value)
                return event
            event.finished_at = m.timestamp  # ни одно правило не сработало: норма
            del self._open[key]
            return event

        return None