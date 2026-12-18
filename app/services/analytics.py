from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Transaction
from app.services.money import cents_to_money

UNCATEGORIZED = "uncategorized"
COLUMNS = ["booked_on", "amount_cents", "category"]


async def load_frame(
    session: AsyncSession, account_id: int, start: date | None, end: date | None
) -> pd.DataFrame:
    statement = select(Transaction.booked_on, Transaction.amount_cents, Transaction.category).where(
        Transaction.account_id == account_id
    )
    if start is not None:
        statement = statement.where(Transaction.booked_on >= start)
    if end is not None:
        statement = statement.where(Transaction.booked_on <= end)
    rows = (await session.execute(statement)).all()
    return build_frame([tuple(row) for row in rows])


def build_frame(rows: list[tuple]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=COLUMNS)
    frame["booked_on"] = pd.to_datetime(frame["booked_on"])
    frame["amount_cents"] = frame["amount_cents"].astype("int64")
    return frame


def summarize(frame: pd.DataFrame) -> dict:
    amounts = frame["amount_cents"]
    return {
        "transactions": int(len(frame)),
        "income": cents_to_money(amounts.clip(lower=0).sum()),
        "expenses": cents_to_money((-amounts).clip(lower=0).sum()),
        "net": cents_to_money(amounts.sum()),
        "first_date": frame["booked_on"].min().date() if not frame.empty else None,
        "last_date": frame["booked_on"].max().date() if not frame.empty else None,
    }


def monthly_totals(frame: pd.DataFrame) -> list[dict]:
    if frame.empty:
        return []
    months = frame["booked_on"].dt.to_period("M")
    grouped = (
        frame.assign(
            month=months,
            income=frame["amount_cents"].clip(lower=0),
            expenses=(-frame["amount_cents"]).clip(lower=0),
        )
        .groupby("month")[["income", "expenses"]]
        .sum()
    )
    full_range = pd.period_range(months.min(), months.max(), freq="M")
    grouped = grouped.reindex(full_range, fill_value=0)
    return [
        {
            "month": str(month),
            "income": cents_to_money(row.income),
            "expenses": cents_to_money(row.expenses),
            "net": cents_to_money(row.income - row.expenses),
        }
        for month, row in grouped.iterrows()
    ]


def category_breakdown(frame: pd.DataFrame) -> list[dict]:
    expenses = frame[frame["amount_cents"] < 0]
    if expenses.empty:
        return []
    grouped = (
        expenses.assign(
            category=expenses["category"].fillna(UNCATEGORIZED),
            spent=-expenses["amount_cents"],
        )
        .groupby("category")
        .agg(total=("spent", "sum"), transactions=("spent", "size"))
        .sort_values(["total", "transactions"], ascending=[False, False])
    )
    grand_total = grouped["total"].sum()
    grouped["share"] = (grouped["total"] / grand_total).round(4)
    return [
        {
            "category": category,
            "total": cents_to_money(row.total),
            "share": float(row.share),
            "transactions": int(row.transactions),
        }
        for category, row in grouped.iterrows()
    ]
