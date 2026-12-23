import asyncio
import os

import aiohttp


class OllamaError(Exception):
    pass


class OllamaClient:

    def __init__(self):
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        self.url = os.getenv(
            "OLLAMA_URL", "http://127.0.0.1:11434"
        ).rstrip("/")

    async def generate(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": 0,
            "options": {
                "temperature": 0.2,
                "num_predict": 300,
            },
        }

        try:
            timeout = aiohttp.ClientTimeout(total=90)

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"{self.url}/api/generate",
                    json=payload
                ) as response:
                    response.raise_for_status()
                    data = await response.json()

        except asyncio.TimeoutError as error:
            raise OllamaError("Превышено время ожидания") from error

        except (aiohttp.ClientError, ValueError) as error:
            raise OllamaError(str(error)) from error

        if not isinstance(data, dict):
            raise OllamaError("Некорректный ответ Ollama")

        result = data.get("response")

        if not isinstance(result, str) or not result.strip():
            raise OllamaError("Модель вернула пустой ответ")

        return result.strip()