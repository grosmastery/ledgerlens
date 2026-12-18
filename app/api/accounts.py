from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import AccountDep, SessionDep
from app.models import Account
from app.schemas import AccountCreate, AccountRead

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
async def create_account(payload: AccountCreate, session: SessionDep) -> Account:
    account = Account(name=payload.name, currency=payload.currency)
    session.add(account)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="account name already exists") from exc
    return account


@router.get("", response_model=list[AccountRead])
async def list_accounts(session: SessionDep) -> list[Account]:
    result = await session.scalars(select(Account).order_by(Account.id))
    return list(result)


@router.get("/{account_id}", response_model=AccountRead)
async def read_account(account: AccountDep) -> Account:
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account: AccountDep, session: SessionDep) -> Response:
    await session.delete(account)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
