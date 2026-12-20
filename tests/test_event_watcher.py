import asyncio
import unittest

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch, call

from monitoring.core.models import Event, Severity
from monitoring.bot.notifications import watch_events


class TestEventWatcher(unittest.IsolatedAsyncioTestCase):

    async def test_no_duplicate_notifications(self):
        event = Event(
            id=11,
            started_at=datetime.now(timezone.utc),
            source_type="system",
            name="host",
            metric="cpu_percent",
            limit=90.0,
            peak_val=97.0,
            last_val=95.0,
            unit="%",
            severity=Severity.CRITICAL,
        )

        bot = AsyncMock()

        with (
            patch(
                "monitoring.bot.notifications.get_latest_event_id",
                return_value=10
            ),
            patch(
                "monitoring.bot.notifications.get_events_after_id",
                side_effect=[[event], []]
            ) as get_events,
            patch(
                "monitoring.bot.notifications.send_event_notification",
                new_callable=AsyncMock
            ) as notify,
            patch(
                "monitoring.bot.notifications.asyncio.sleep",
                side_effect=[None, asyncio.CancelledError()]
            )
        ):
            with self.assertRaises(asyncio.CancelledError):
                await watch_events(bot, {101})

        notify.assert_awaited_once_with(bot, {101}, event)

        self.assertEqual(
            get_events.call_args_list,
            [call(10), call(11)]
        )