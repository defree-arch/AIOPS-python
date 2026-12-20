import unittest

from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from monitoring.core.models import Metric, Event, Severity
from monitoring.database.repository import save_metrics, save_event
from monitoring.reports.generator import generate_report


class TestReports(unittest.TestCase):

    def test_empty_report(self):
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"

            report = generate_report(db_path=db_path)

            self.assertIn("Нет сохранённых метрик", report)
            self.assertIn("Всего событий за период: 0", report)

    def test_report_with_data(self):
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            now = datetime.now(timezone.utc)

            metrics = [
                Metric(now, "system", "host", "cpu_percent", 20.0, "%"),
                Metric(now, "system", "host", "cpu_percent", 60.0, "%"),
            ]

            save_metrics(metrics, db_path=db_path)

            event = Event(
                started_at=now - timedelta(hours=1),
                source_type="system",
                name="host",
                metric="cpu_percent",
                limit=90.0,
                peak_val=97.0,
                last_val=95.0,
                unit="%",
                severity=Severity.CRITICAL,
            )

            save_event(event, db_path=db_path)

            report = generate_report(db_path=db_path)

            self.assertIn("среднее 40.0%", report)
            self.assertIn("максимум 60.0%", report)
            self.assertIn("CRITICAL: 1", report)
            self.assertIn("Активных на конец периода: 1", report)