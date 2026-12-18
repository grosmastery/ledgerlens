from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CategoryRule
from app.services.llm_categorizer import LLMCategorizer, lookup_key


@dataclass(frozen=True, slots=True)
class CategoryDecision:
    category: str | None
    source: str | None


async def load_rules(session: AsyncSession) -> list[CategoryRule]:
    result = await session.scalars(
        select(CategoryRule).order_by(CategoryRule.priority, CategoryRule.id)
    )
    return list(result)


def categorize(description: str, rules: Sequence[CategoryRule]) -> str | None:
    text = description.casefold()
    for rule in rules:
        if rule.pattern.casefold() in text:
            return rule.category
    return None


async def decide_categories(
    items: Sequence[tuple[str, int]],
    rules: Sequence[CategoryRule],
    llm: LLMCategorizer | None,
) -> list[CategoryDecision]:
    llm_results = await llm.categorize_many(items) if llm is not None else {}
    decisions = []
    for description, amount_cents in items:
        llm_category = llm_results.get(lookup_key(description, amount_cents))
        if llm_category is not None:
            decisions.append(CategoryDecision(llm_category, "llm"))
            continue
        rule_category = categorize(description, rules)
        decisions.append(CategoryDecision(rule_category, "rule" if rule_category else None))
    return decisions
