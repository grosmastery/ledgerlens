from fastapi import APIRouter

from app.api.deps import AccountDep, PeriodDep, SessionDep
from app.schemas import CategoryRow, MonthlyRow, Summary
from app.services import analytics

router = APIRouter(prefix="/accounts/{account_id}/analytics", tags=["analytics"])


@router.get("/summary", response_model=Summary)
async def summary(account: AccountDep, session: SessionDep, period: PeriodDep) -> dict:
    frame = await analytics.load_frame(session, account.id, period.start, period.end)
    return analytics.summarize(frame)


@router.get("/monthly", response_model=list[MonthlyRow])
async def monthly(account: AccountDep, session: SessionDep, period: PeriodDep) -> list[dict]:
    frame = await analytics.load_frame(session, account.id, period.start, period.end)
    return analytics.monthly_totals(frame)


@router.get("/categories", response_model=list[CategoryRow])
async def categories(account: AccountDep, session: SessionDep, period: PeriodDep) -> list[dict]:
    frame = await analytics.load_frame(session, account.id, period.start, period.end)
    return analytics.category_breakdown(frame)
