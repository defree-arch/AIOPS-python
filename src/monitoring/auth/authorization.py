
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject


def parse_allowed_user_ids(raw_ids: str | None) -> set[int]:
    if not raw_ids or not raw_ids.strip():
        return set()

    user_ids = set()

    for item in raw_ids.split(","):
        item = item.strip()

        try:
            user_id = int(item)
        except ValueError:
            raise ValueError("Некорректный Telegram ID")

        if user_id <= 0:
            raise ValueError("Telegram ID должен быть положительным")

        user_ids.add(user_id)

    return user_ids


class AuthorizationMiddleware(BaseMiddleware):

    def __init__(self, allowed_user_ids: set[int]):
        self.allowed_user_ids = allowed_user_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:

        user = getattr(event, "from_user", None)
        user_id = getattr(user, "id", None)

        if user_id not in self.allowed_user_ids:
            answer = getattr(event, "answer", None)

            if answer is not None:
                await answer("У вас нет доступа к этому боту.")

            return None

        return await handler(event, data)
