
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from monitoring.auth.authorization import (
    AuthorizationMiddleware,
    parse_allowed_user_ids,
)


class TestParseAllowedUserIds(unittest.TestCase):

    def test_parse_multiple_ids(self):
        result = parse_allowed_user_ids("123, 456, 789")
        self.assertEqual(result, {123, 456, 789})

    def test_empty_list(self):
        result = parse_allowed_user_ids("")
        self.assertEqual(result, set())

    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            parse_allowed_user_ids("abc")


class TestAuthorizationMiddleware(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.handler = AsyncMock()
        self.event = SimpleNamespace(
            from_user=SimpleNamespace(id=123),
            answer=AsyncMock(),
        )

    async def test_allowed_user(self):
        middleware = AuthorizationMiddleware({123})

        await middleware(self.handler, self.event, {})

        self.handler.assert_awaited_once()
        self.event.answer.assert_not_awaited()

    async def test_denied_user(self):
        middleware = AuthorizationMiddleware({456})

        await middleware(self.handler, self.event, {})

        self.handler.assert_not_awaited()
        self.event.answer.assert_awaited_once_with(
            "У вас нет доступа к этому боту."
        )

    async def test_empty_allowlist(self):
        middleware = AuthorizationMiddleware(set())

        await middleware(self.handler, self.event, {})

        self.handler.assert_not_awaited()
        self.event.answer.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
