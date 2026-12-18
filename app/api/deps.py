from datetime import date
from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Account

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
