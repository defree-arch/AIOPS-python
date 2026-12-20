import logging
from dataclasses import dataclass

from monitoring.core.models import Event
from monitoring.ai.ollama_client import OllamaClient, OllamaError


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnalysisResult:
    text: str
    used_ai: bool


def build_event_prompt(event: Event) -> str:
    return f"""
Ты специалист по мониторингу компьютерных систем.

Проанализируй событие:

Тип источника: {event.source_type}
Источник: {event.name}
Метрика: {event.metric}
Уровень: {event.severity.name}
Порог: {event.limit} {event.unit}
Пиковое значение: {event.peak_val} {event.unit}
Последнее значение: {event.last_val} {event.unit}

Ответь на русском языке:
1. В чём заключается проблема?
2. Какие возможные причины?
3. Какие безопасные действия помогут проверить проблему?

Не выдумывай отсутствующие данные.
Не утверждай, что возможная причина точно установлена.
Ответ должен быть кратким.
"""


async def analyze_event(
    event: Event,
    client: OllamaClient | None = None
) -> AnalysisResult:

    client = client or OllamaClient()

    try:
        text = await client.generate(build_event_prompt(event))

        return AnalysisResult(
            text=text,
            used_ai=True
        )

    except OllamaError as error:
        logger.warning("Ollama недоступна: %s", error)

        return AnalysisResult(
            text=(
                f"Нарушение порога метрики {event.metric}.\n"
                f"Пиковое значение: {event.peak_val}{event.unit}.\n"
                "AI-анализ недоступен. Причина не установлена."
            ),
            used_ai=False
        )