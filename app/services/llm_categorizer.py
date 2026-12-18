import asyncio
import hashlib
import json
import logging
from collections.abc import Iterable
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.llm.client import LLMClient, LLMError

logger = logging.getLogger(__name__)

Category = Literal[
    "groceries",
    "dining",
    "transport",
    "utilities",
    "housing",
    "health",
    "entertainment",
    "subscriptions",
    "shopping",
    "travel",
    "income",
    "transfers",
    "other",
]
CATEGORIES: tuple[str, ...] = get_args(Category)

SYSTEM_PROMPT = (
    "You categorize bank transactions. "
    "Choose exactly one category from this list: "
    + ", ".join(CATEGORIES)
    + ". Respond with a JSON object with two keys: "
    '"category" (one of the listed values) and '
    '"confidence" (a number from 0 to 1). '
    "Do not add any other keys or text."
)
PROMPT_VERSION = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:12]


class LLMCategorization(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    category: Category
    confidence: float = Field(ge=0, le=1)


def build_messages(description: str, amount_cents: int) -> list[dict[str, str]]:
    direction = "income" if amount_cents > 0 else "expense"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps({"description": description, "type": direction})},
    ]


def parse_response(raw: str) -> LLMCategorization:
    return LLMCategorization.model_validate_json(raw.strip())


class LLMCategorizer:
    def __init__(
        self,
        client: LLMClient,
        *,
        min_confidence: float = 0.7,
        timeout_seconds: float = 10.0,
        concurrency: int = 4,
    ) -> None:
        self._client = client
        self._min_confidence = min_confidence
        self._timeout = timeout_seconds
        self._semaphore = asyncio.Semaphore(concurrency)

    async def categorize(self, description: str, amount_cents: int) -> str | None:
        if not description.strip():
            return None
        async with self._semaphore:
            try:
                raw = await asyncio.wait_for(
                    self._client.complete(build_messages(description, amount_cents)),
                    timeout=self._timeout,
                )
                result = parse_response(raw)
            except TimeoutError:
                logger.warning("llm_fallback reason=timeout")
                return None
            except LLMError as exc:
                logger.warning("llm_fallback reason=client_error detail=%s", exc)
                return None
            except ValidationError as exc:
                logger.warning("llm_fallback reason=invalid_output errors=%d", exc.error_count())
                return None
        if result.confidence < self._min_confidence:
            logger.info("llm_fallback reason=low_confidence value=%.2f", result.confidence)
            return None
        return result.category

    async def categorize_many(
        self, items: Iterable[tuple[str, int]]
    ) -> dict[tuple[str, bool], str | None]:
        keys: dict[tuple[str, bool], tuple[str, int]] = {}
        for description, amount_cents in items:
            keys.setdefault((description.casefold(), amount_cents > 0), (description, amount_cents))
        results = await asyncio.gather(
            *(self.categorize(description, amount) for description, amount in keys.values())
        )
        return dict(zip(keys, results, strict=True))


def lookup_key(description: str, amount_cents: int) -> tuple[str, bool]:
    return description.casefold(), amount_cents > 0
