import unittest
from datetime import datetime, timezone

from monitoring.core.models import Metric
from monitoring.bot.formatters import format_system_metrics


class TestFormatters(unittest.TestCase):

    def test_empty_metrics(self):
        result = format_system_metrics([])

        self.assertEqual(
            result,
            "Не удалось получить системные метрики."
        )

    def test_partial_metrics(self):
        metrics = [
            Metric(
                datetime.now(timezone.utc),
                "system",
                "host",
                "cpu_percent",
                30.0,
                "%"
            )
        ]

        result = format_system_metrics(metrics)

        self.assertIn("CPU: 30.0%", result)
        self.assertIn("Оперативная память: нет данных", result)
        self.assertIn("Диск: нет данных", result)