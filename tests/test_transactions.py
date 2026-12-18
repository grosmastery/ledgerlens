from fastapi import FastAPI
from httpx import AsyncClient

from tests.conftest import STATEMENT, upload, use_llm
from tests.llm_fakes import FakeLLMClient, answer


async def test_import_statement_and_skip_duplicates(client: AsyncClient, account_id: int) -> None:
    first = await upload(client, account_id, STATEMENT)
    assert first == {
        "received": 6,
        "imported": 6,
        "duplicates": 0,
        "categorized": 0,
        "categorized_by_llm": 0,
    }

    second = await upload(client, account_id, STATEMENT)
    assert second == {
        "received": 6,
        "imported": 0,
        "duplicates": 6,
        "categorized": 0,
        "categorized_by_llm": 0,
    }

    page = (await client.get(f"/accounts/{account_id}/transactions")).json()
    assert page["total"] == 6
    assert page["items"][0]["description"] == "ATB market"
    assert page["items"][0]["amount"] == "-31.25"


async def test_import_rejects_bad_file(client: AsyncClient, account_id: int) -> None:
    response = await client.post(
        f"/accounts/{account_id}/statements",
        files={"file": ("statement.csv", b"date,note\n2026-01-01,x\n", "text/csv")},
    )
    assert response.status_code == 422
    assert "amount" in response.json()["detail"]


async def test_import_for_unknown_account(client: AsyncClient) -> None:
    response = await client.post(
        "/accounts/999/statements",
        files={"file": ("statement.csv", STATEMENT.encode(), "text/csv")},
    )
    assert response.status_code == 404


async def test_rules_categorize_on_import(client: AsyncClient, account_id: int) -> None:
    await client.post("/rules", json={"pattern": "silpo", "category": "Groceries"})
    await client.post("/rules", json={"pattern": "atb", "category": "groceries"})
    await client.post("/rules", json={"pattern": "uber", "category": "transport"})

    result = await upload(client, account_id, STATEMENT)
    assert result["categorized"] == 4

    page = await client.get(
        f"/accounts/{account_id}/transactions", params={"category": "groceries"}
    )
    assert page.json()["total"] == 3


async def test_recategorize_after_new_rule(client: AsyncClient, account_id: int) -> None:
    await upload(client, account_id, STATEMENT)
    await client.post("/rules", json={"pattern": "netflix", "category": "subscriptions"})

    response = await client.post(f"/accounts/{account_id}/transactions/recategorize")
    assert response.json() == {"updated": 1, "categorized_by_llm": 0}


async def test_rule_priority_wins(client: AsyncClient, account_id: int) -> None:
    await client.post("/rules", json={"pattern": "market", "category": "shopping", "priority": 50})
    await client.post("/rules", json={"pattern": "atb", "category": "groceries", "priority": 10})
    await upload(client, account_id, STATEMENT)

    page = await client.get(
        f"/accounts/{account_id}/transactions", params={"category": "groceries"}
    )
    assert [item["description"] for item in page.json()["items"]] == ["ATB market"]


async def test_delete_rule(client: AsyncClient) -> None:
    created = await client.post("/rules", json={"pattern": "uber", "category": "transport"})
    rule_id = created.json()["id"]
    assert (await client.delete(f"/rules/{rule_id}")).status_code == 204
    assert (await client.delete(f"/rules/{rule_id}")).status_code == 404
    assert (await client.get("/rules")).json() == []


async def test_llm_categorizes_on_import(
    application: FastAPI, client: AsyncClient, account_id: int
) -> None:
    use_llm(application, FakeLLMClient())
    result = await upload(client, account_id, STATEMENT)
    assert result["categorized"] == 6
    assert result["categorized_by_llm"] == 6

    page = await client.get(
        f"/accounts/{account_id}/transactions", params={"category": "groceries"}
    )
    assert page.json()["total"] == 3


async def test_rules_fill_in_when_llm_output_is_invalid(
    application: FastAPI, client: AsyncClient, account_id: int
) -> None:
    def responder(description: str, direction: str) -> str:
        return "oops" if "uber" in description.casefold() else answer("other", 0.2)

    use_llm(application, FakeLLMClient(responder))
    await client.post("/rules", json={"pattern": "uber", "category": "transport"})
    result = await upload(client, account_id, STATEMENT)
    assert result["categorized"] == 1
    assert result["categorized_by_llm"] == 0


async def test_recategorize_uses_llm(
    application: FastAPI, client: AsyncClient, account_id: int
) -> None:
    await upload(client, account_id, STATEMENT)
    use_llm(application, FakeLLMClient())
    response = await client.post(f"/accounts/{account_id}/transactions/recategorize")
    assert response.json() == {"updated": 6, "categorized_by_llm": 6}
