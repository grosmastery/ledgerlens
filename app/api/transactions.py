from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select

from app.api.deps import AccountDep, LLMCategorizerDep, PeriodDep, SessionDep
from app.config import get_settings
from app.models import Transaction
from app.schemas import ImportResult, RecategorizeResult, TransactionPage
from app.services.categorizer import decide_categories, load_rules
from app.services.importer import StatementError, parse_statement

router = APIRouter(prefix="/accounts/{account_id}", tags=["transactions"])


@router.post("/statements", response_model=ImportResult, status_code=status.HTTP_201_CREATED)
async def import_statement(
    account: AccountDep,
    session: SessionDep,
    llm: LLMCategorizerDep,
    file: Annotated[UploadFile, File(description="CSV bank statement")],
    day_first: Annotated[bool, Query(description="Parse dates as DD/MM/YYYY")] = False,
) -> ImportResult:
    limit = get_settings().max_upload_bytes
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail="statement is too large")

    try:
        parsed = parse_statement(content, day_first=day_first)
    except StatementError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    fingerprints = [item.fingerprint for item in parsed]
    existing = set(
        await session.scalars(
            select(Transaction.fingerprint).where(
                Transaction.account_id == account.id,
                Transaction.fingerprint.in_(fingerprints),
            )
        )
    )
    fresh = [item for item in parsed if item.fingerprint not in existing]
    decisions = await decide_categories(
        [(item.description, item.amount_cents) for item in fresh],
        await load_rules(session),
        llm,
    )
    new_transactions = [
        Transaction(
            account_id=account.id,
            booked_on=item.booked_on,
            description=item.description,
            amount_cents=item.amount_cents,
            category=decision.category,
            fingerprint=item.fingerprint,
        )
        for item, decision in zip(fresh, decisions, strict=True)
    ]
    session.add_all(new_transactions)
    await session.commit()

    return ImportResult(
        received=len(parsed),
        imported=len(new_transactions),
        duplicates=len(parsed) - len(new_transactions),
        categorized=sum(1 for decision in decisions if decision.category is not None),
        categorized_by_llm=sum(1 for decision in decisions if decision.source == "llm"),
    )


@router.get("/transactions", response_model=TransactionPage)
async def list_transactions(
    account: AccountDep,
    session: SessionDep,
    period: PeriodDep,
    category: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionPage:
    conditions = [Transaction.account_id == account.id]
    if period.start is not None:
        conditions.append(Transaction.booked_on >= period.start)
    if period.end is not None:
        conditions.append(Transaction.booked_on <= period.end)
    if category is not None:
        conditions.append(Transaction.category == category.lower())

    total = await session.scalar(select(func.count()).select_from(Transaction).where(*conditions))
    items = await session.scalars(
        select(Transaction)
        .where(*conditions)
        .order_by(Transaction.booked_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return TransactionPage.model_validate(
        {"total": total or 0, "items": list(items)}, from_attributes=True
    )


@router.post("/transactions/recategorize", response_model=RecategorizeResult)
async def recategorize(
    account: AccountDep, session: SessionDep, llm: LLMCategorizerDep
) -> RecategorizeResult:
    transactions = list(
        await session.scalars(select(Transaction).where(Transaction.account_id == account.id))
    )
    decisions = await decide_categories(
        [(item.description, item.amount_cents) for item in transactions],
        await load_rules(session),
        llm,
    )
    updated = 0
    for transaction, decision in zip(transactions, decisions, strict=True):
        if decision.category != transaction.category:
            transaction.category = decision.category
            updated += 1
    await session.commit()
    return RecategorizeResult(
        updated=updated,
        categorized_by_llm=sum(1 for decision in decisions if decision.source == "llm"),
    )
