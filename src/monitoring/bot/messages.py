"""Разбиение длинных сообщений перед отправкой в Telegram."""
def split_message(text: str, limit: int = 3500) -> list[str]:
    # UTF-16: эмодзи могут занимать две единицы длины.
    if limit < 2:
        raise ValueError("Слишком маленький лимит")
    parts = []
    chunk = []
    size = 0
    for char in text:
        width = 2 if ord(char) > 0xFFFF else 1
        if size + width > limit:
            parts.append("".join(chunk))
            chunk = []
            size = 0
        chunk.append(char)
        size += width
    if chunk:
        parts.append("".join(chunk))
    return parts


async def answer_long(message, text: str) -> None:
    for part in split_message(text):
        await message.answer(part)
