from fastapi import FastAPI

from app.api import accounts, analytics, rules, transactions


def create_app() -> FastAPI:
    application = FastAPI(
        title="LedgerLens",
        version="0.1.0",
        summary="Import bank statements, categorize transactions and analyze spending.",
    )
    application.include_router(accounts.router)
    application.include_router(transactions.router)
    application.include_router(rules.router)
    application.include_router(analytics.router)

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
