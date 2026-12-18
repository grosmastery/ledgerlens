import os
from collections.abc import AsyncIterator

os.environ.setdefault("LEDGERLENS_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import create_app


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    application = create_app()

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_session] = override_session
    transport = ASGITransport(app=application)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
async def account_id(client: AsyncClient) -> int:
    response = await client.post("/accounts", json={"name": "Main card", "currency": "eur"})
    assert response.status_code == 201
    return response.json()["id"]


STATEMENT = (
    "Date,Description,Amount\n"
    "2026-01-03,Salary ACME Corp,2500.00\n"
    "2026-01-05,SILPO supermarket,-54.30\n"
    "2026-01-05,SILPO supermarket,-54.30\n"
    "2026-01-12,Uber trip,-12.40\n"
    "2026-03-02,Netflix subscription,-9.99\n"
    "2026-03-15,ATB market,-31.25\n"
)


async def upload(client: AsyncClient, account: int, content: str, **params) -> dict:
    response = await client.post(
        f"/accounts/{account}/statements",
        params=params,
        files={"file": ("statement.csv", content.encode(), "text/csv")},
    )
    assert response.status_code == 201, response.text
    return response.json()
