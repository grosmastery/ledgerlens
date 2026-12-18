import asyncio
import json
from collections.abc import Callable

from app.llm.client import LLMError

KEYWORDS = {
    "groceries": ("silpo", "atb", "novus", "supermarket"),
    "dining": ("puzata", "starbucks", "coffee", "restaurant", "lunch"),
    "transport": ("uber", "bolt", "metro", "fuel"),
    "utilities": ("electricity", "kyivstar", "mobile"),
    "housing": ("rent",),
    "health": ("pharmacy", "dental", "clinic"),
    "entertainment": ("cinema", "steam"),
    "subscriptions": ("netflix", "spotify"),
    "shopping": ("rozetka", "zara"),
    "travel": ("flight", "hotel"),
    "transfers": ("transfer",),
}


def answer(category: str, confidence: float = 0.95) -> str:
    return json.dumps({"category": category, "confidence": confidence})


def keyword_model(description: str, direction: str) -> str:
    if direction == "income":
        return answer("income")
    text = description.casefold()
    for category, words in KEYWORDS.items():
        if any(word in text for word in words):
            return answer(category)
    return answer("other", 0.3)


class FakeLLMClient:
    def __init__(
        self,
        responder: Callable[[str, str], str] | None = None,
        *,
        delay: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self.responder = responder or keyword_model
        self.delay = delay
        self.error = error
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        payload = json.loads(messages[-1]["content"])
        return self.responder(payload["description"], payload["type"])


def failing_client() -> FakeLLMClient:
    return FakeLLMClient(error=LLMError("LLM request failed: ConnectError"))
