from datetime import date

from httpx import AsyncClient

from app.services.analytics import build_frame, category_breakdown, monthly_totals, summarize
from tests.conftest import STATEMENT, upload


def test_summarize_empty_frame() -> None:
    result = summarize(build_frame([]))
    assert result["transactions"] == 0
    assert result["first_date"] is None
    assert str(result["net"]) == "0.00"


def test_monthly_totals_fill_gaps() -> None:
    frame = build_frame(
        [
            (date(2026, 1, 10), 1000, None),
            (date(2026, 3, 1), -250, "food"),
        ]
    )
    months = [row["month"] for row in monthly_totals(frame)]
    assert months == ["2026-01", "2026-02", "2026-03"]


def test_category_breakdown_ignores_income() -> None:
    frame = build_frame(
        [
            (date(2026, 1, 1), 5000, "salary"),
            (date(2026, 1, 2), -300, "food"),
            (date(2026, 1, 3), -100, None),
        ]
    )
    rows = category_breakdown(frame)
    assert [row["category"] for row in rows] == ["food", "uncategorized"]
    assert rows[0]["share"] == 0.75


async def test_summary_endpoint(client: AsyncClient, account_id: int) -> None:
    await upload(client, account_id, STATEMENT)
    response = await client.get(f"/accounts/{account_id}/analytics/summary")
    assert response.json() == {
        "transactions": 6,
        "income": "2500.00",
        "expenses": "162.24",
        "net": "2337.76",
        "first_date": "2026-01-03",
        "last_date": "2026-03-15",
    }


async def test_summary_respects_period(client: AsyncClient, account_id: int) -> None:
    await upload(client, account_id, STATEMENT)
    response = await client.get(
        f"/accounts/{account_id}/analytics/summary",
        params={"start": "2026-03-01", "end": "2026-03-31"},
    )
    assert response.json()["expenses"] == "41.24"


async def test_invalid_period_rejected(client: AsyncClient, account_id: int) -> None:
    response = await client.get(
        f"/accounts/{account_id}/analytics/summary",
        params={"start": "2026-04-01", "end": "2026-03-01"},
    )
    assert response.status_code == 422


async def test_monthly_endpoint(client: AsyncClient, account_id: int) -> None:
    await upload(client, account_id, STATEMENT)
    rows = (await client.get(f"/accounts/{account_id}/analytics/monthly")).json()
    assert rows == [
        {"month": "2026-01", "income": "2500.00", "expenses": "121.00", "net": "2379.00"},
        {"month": "2026-02", "income": "0.00", "expenses": "0.00", "net": "0.00"},
        {"month": "2026-03", "income": "0.00", "expenses": "41.24", "net": "-41.24"},
    ]


async def test_categories_endpoint(client: AsyncClient, account_id: int) -> None:
    await client.post("/rules", json={"pattern": "silpo", "category": "groceries"})
    await upload(client, account_id, STATEMENT)
    rows = (await client.get(f"/accounts/{account_id}/analytics/categories")).json()
    assert rows[0] == {
        "category": "groceries",
        "total": "108.60",
        "share": 0.6694,
        "transactions": 2,
    }
    assert rows[1]["category"] == "uncategorized"
