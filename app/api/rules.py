from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import SessionDep
from app.models import CategoryRule
from app.schemas import RuleCreate, RuleRead

router = APIRouter(prefix="/rules", tags=["rules"])


@router.post("", response_model=RuleRead, status_code=status.HTTP_201_CREATED)
async def create_rule(payload: RuleCreate, session: SessionDep) -> CategoryRule:
    rule = CategoryRule(**payload.model_dump())
    session.add(rule)
    await session.commit()
    return rule


@router.get("", response_model=list[RuleRead])
async def list_rules(session: SessionDep) -> list[CategoryRule]:
    result = await session.scalars(
        select(CategoryRule).order_by(CategoryRule.priority, CategoryRule.id)
    )
    return list(result)


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(rule_id: int, session: SessionDep) -> Response:
    rule = await session.get(CategoryRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="rule not found")
    await session.delete(rule)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
