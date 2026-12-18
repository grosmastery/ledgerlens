from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_session
from app.llm.client import OpenAICompatibleClient
from app.models import Account
from app.services.llm_categorizer import LLMCategorizer

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_account(account_id: int, session: SessionDep) -> Account:
    account = await session.get(Account, account_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="account not found")
    return account


AccountDep = Annotated[Account, Depends(get_account)]


class Period:
    def __init__(
        self,
        start: Annotated[date | None, Query()] = None,
        end: Annotated[date | None, Query()] = None,
    ) -> None:
        if start is not None and end is not None and start > end:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, detail="start must not be after end"
            )
        self.start = start
        self.end = end


PeriodDep = Annotated[Period, Depends()]


async def get_llm_categorizer() -> AsyncIterator[LLMCategorizer | None]:
    settings = get_settings()
    if not settings.llm_enabled:
        yield None
        return
    async with httpx.AsyncClient() as http:
        client = OpenAICompatibleClient(
            http,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "",
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        yield LLMCategorizer(
            client,
            min_confidence=settings.llm_min_confidence,
            timeout_seconds=settings.llm_timeout_seconds,
            concurrency=settings.llm_concurrency,
        )


LLMCategorizerDep = Annotated[LLMCategorizer | None, Depends(get_llm_categorizer)]
