"""Thin async wrapper around Ollama with Qwen3 thinking-token stripping."""
import re

import ollama

from app.config import settings


def _strip_thinking(text: str) -> str:
    """Remove <think>…</think> blocks that Qwen3 emits in extended-thinking mode."""
    return re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()


async def chat(system: str, user: str, temperature: float = 0.1) -> str:
    client = ollama.AsyncClient(host=settings.OLLAMA_BASE_URL)
    response = await client.chat(
        model=settings.OLLAMA_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        options={"temperature": temperature, "num_predict": 2048},
    )
    return _strip_thinking(response.message.content)
