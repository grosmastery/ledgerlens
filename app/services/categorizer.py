from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CategoryRule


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
