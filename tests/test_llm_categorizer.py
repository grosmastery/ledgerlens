import csv
import json
from pathlib import Path

import httpx
import pytest

from app.llm.client import LLMError, OpenAICompatibleClient
from app.services.categorizer import CategoryDecision, decide_categories
from app.services.llm_categorizer import (
    CATEGORIES,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    LLMCategorizer,
    build_messages,
)
from tests.llm_fakes import FakeLLMClient, answer, failing_client

LABELED = Path(__file__).parent / "data" / "labeled_transactions.csv"
PINNED_PROMPT_VERSION = "0583f6ca58bf"
MIN_ACCURACY = 0.9


async def test_valid_answer_is_used() -> None:
    categorizer = LLMCategorizer(FakeLLMClient(lambda d, t: answer("dining")))
    assert await categorizer.categorize("Starbucks", -450) == "dining"


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        '{"category": "dining"}',
        '{"category": "dining", "confidence": "0.9"}',
        '{"category": "dining", "confidence": 0.9, "reason": "coffee"}',
        '{"category": "dining", "confidence": 1.5}',
        '```json\n{"category": "dining", "confidence": 0.9}\n```',
        "[]",
        "",
    ],
)
async def test_malformed_output_falls_back(raw: str) -> None:
    categorizer = LLMCategorizer(FakeLLMClient(lambda d, t: raw))
    assert await categorizer.categorize("Starbucks", -450) is None


@pytest.mark.parametrize("category", ["Dining", "coffee", "crypto", ""])
async def test_unknown_category_falls_back(category: str) -> None:
    categorizer = LLMCategorizer(FakeLLMClient(lambda d, t: answer(category)))
    assert await categorizer.categorize("Starbucks", -450) is None


async def test_low_confidence_falls_back() -> None:
    client = FakeLLMClient(lambda d, t: answer("dining", 0.69))
    categorizer = LLMCategorizer(client, min_confidence=0.7)
    assert await categorizer.categorize("Starbucks", -450) is None


async def test_timeout_falls_back() -> None:
    categorizer = LLMCategorizer(FakeLLMClient(delay=1.0), timeout_seconds=0.05)
    assert await categorizer.categorize("Starbucks", -450) is None


async def test_client_error_falls_back() -> None:
    categorizer = LLMCategorizer(failing_client())
    assert await categorizer.categorize("Starbucks", -450) is None


async def test_blank_description_skips_model() -> None:
    client = FakeLLMClient()
    assert await LLMCategorizer(client).categorize("   ", -100) is None
    assert client.calls == []


async def test_duplicate_descriptions_are_sent_once() -> None:
    client = FakeLLMClient()
    categorizer = LLMCategorizer(client)
    await categorizer.categorize_many(
        [("Uber trip", -100), ("UBER TRIP", -250), ("Uber trip", 500)]
    )
    assert len(client.calls) == 2


async def test_rules_used_when_model_fails() -> None:
    class Rule:
        pattern = "starbucks"
        category = "coffee"

    decisions = await decide_categories(
        [("Starbucks", -450), ("Unknown shop", -100)],
        [Rule()],
        LLMCategorizer(FakeLLMClient(lambda d, t: "garbage")),
    )
    assert decisions == [CategoryDecision("coffee", "rule"), CategoryDecision(None, None)]


def test_prompt_lists_every_category_and_pins_settings() -> None:
    messages = build_messages("Netflix", -999)
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert all(category in SYSTEM_PROMPT for category in CATEGORIES)
    assert json.loads(messages[1]["content"]) == {"description": "Netflix", "type": "expense"}


def test_prompt_changes_require_reevaluation() -> None:
    assert PROMPT_VERSION == PINNED_PROMPT_VERSION, (
        "The system prompt changed. Run `pytest -m llm_live` with a real model, "
        "check that accuracy stays above the threshold, then update PINNED_PROMPT_VERSION."
    )


def load_labeled() -> list[tuple[str, int, str]]:
    with LABELED.open() as handle:
        return [
            (row["description"], 100 if row["type"] == "income" else -100, row["expected"])
            for row in csv.DictReader(handle)
        ]


def test_labeled_set_uses_known_categories() -> None:
    assert {expected for _, _, expected in load_labeled()} <= set(CATEGORIES)


async def evaluate(categorizer: LLMCategorizer) -> float:
    rows = load_labeled()
    results = await categorizer.categorize_many((d, a) for d, a, _ in rows)
    correct = sum(1 for d, a, expected in rows if results[(d.casefold(), a > 0)] == expected)
    return correct / len(rows)


async def test_labeled_regression_pipeline() -> None:
    assert await evaluate(LLMCategorizer(FakeLLMClient())) >= MIN_ACCURACY


@pytest.mark.llm_live
async def test_labeled_regression_live_model() -> None:
    from app.config import get_settings

    settings = get_settings()
    if not settings.llm_enabled:
        pytest.skip("LEDGERLENS_LLM_API_KEY is not set")
    async with httpx.AsyncClient() as http:
        client = OpenAICompatibleClient(
            http,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "",
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        accuracy = await evaluate(LLMCategorizer(client, timeout_seconds=30))
    assert accuracy >= MIN_ACCURACY


async def test_openai_client_sends_deterministic_request() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": answer("travel")}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = OpenAICompatibleClient(
            http, base_url="https://llm.test/v1/", api_key="k", model="m", timeout_seconds=5
        )
        content = await client.complete(build_messages("Ryanair", -5000))

    assert json.loads(content)["category"] == "travel"
    assert seen["url"] == "https://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["model"] == "m"
    assert seen["body"]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500, json={}), httpx.Response(200, json={"choices": []})],
)
async def test_openai_client_wraps_errors(response: httpx.Response) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: response)) as http:
        client = OpenAICompatibleClient(
            http, base_url="https://llm.test/v1", api_key="k", model="m", timeout_seconds=5
        )
        with pytest.raises(LLMError):
            await client.complete(build_messages("x", -1))
