from httpx import AsyncClient


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.json() == {"status": "ok"}


async def test_create_and_read_account(client: AsyncClient, account_id: int) -> None:
    response = await client.get(f"/accounts/{account_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Main card"
    assert body["currency"] == "EUR"


async def test_duplicate_account_name_conflicts(client: AsyncClient, account_id: int) -> None:
    response = await client.post("/accounts", json={"name": "Main card", "currency": "USD"})
    assert response.status_code == 409


async def test_invalid_currency_rejected(client: AsyncClient) -> None:
    response = await client.post("/accounts", json={"name": "Cash", "currency": "E1R"})
    assert response.status_code == 422


async def test_list_and_delete_account(client: AsyncClient, account_id: int) -> None:
    listing = await client.get("/accounts")
    assert [item["id"] for item in listing.json()] == [account_id]

    deleted = await client.delete(f"/accounts/{account_id}")
    assert deleted.status_code == 204
    assert (await client.get(f"/accounts/{account_id}")).status_code == 404
