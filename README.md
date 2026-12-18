# LedgerLens

LedgerLens is an asynchronous REST API for personal finance analytics. Upload CSV bank statements, let rules categorize transactions automatically, and get spending insights computed with pandas.

## Features

- Accounts with an ISO 4217 currency
- CSV statement import with column aliases, `,` or `;` delimiters, and European or US number formats
- Idempotent imports: re-uploading the same statement never creates duplicates, while genuinely repeated transactions on the same day are kept
- Rule-based categorization with priorities, applied on import and on demand
- Analytics: period summary, month-by-month totals with empty months filled in, and expense breakdown by category with shares
- Money stored as integer cents and returned as exact decimal strings

## Tech stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL, pandas, NumPy, pytest, Ruff, Docker Compose, GitHub Actions.

## Quick start

```bash
docker compose up --build
```

The API is available at http://localhost:8000 and the interactive docs at http://localhost:8000/docs.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Run the checks:

```bash
ruff check .
ruff format --check .
pytest
```

Tests run against an in-memory SQLite database, so no running PostgreSQL is needed.

## Usage example

```bash
curl -X POST localhost:8000/accounts -H "Content-Type: application/json" \
  -d '{"name": "Main card", "currency": "EUR"}'

curl -X POST localhost:8000/rules -H "Content-Type: application/json" \
  -d '{"pattern": "silpo", "category": "groceries"}'

curl -X POST localhost:8000/accounts/1/statements -F "file=@examples/statement.csv"

curl "localhost:8000/accounts/1/analytics/categories?start=2026-11-01&end=2026-12-31"
```

## Statement format

A statement is a UTF-8 CSV file with a header row. Column names are matched case-insensitively:

| Field | Required | Accepted headers |
| --- | --- | --- |
| Date | yes | `date`, `booked_on`, `booking_date`, `transaction_date`, `posted`, `posted_date` |
| Amount | yes | `amount`, `sum`, `value` |
| Description | no | `description`, `details`, `memo`, `narrative`, `payee`, `merchant` |

Negative amounts are expenses and positive amounts are income. Amounts such as `-1,234.56`, `-1.234,56` and `(12.50)` are supported. Pass `day_first=true` for `DD/MM/YYYY` dates.

## API overview

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/accounts` | Create an account |
| `GET` | `/accounts` | List accounts |
| `GET` | `/accounts/{id}` | Get an account |
| `DELETE` | `/accounts/{id}` | Delete an account and its transactions |
| `POST` | `/accounts/{id}/statements` | Import a CSV statement |
| `GET` | `/accounts/{id}/transactions` | List transactions with period, category and pagination filters |
| `POST` | `/accounts/{id}/transactions/recategorize` | Re-apply categorization rules |
| `POST` | `/rules` | Create a categorization rule |
| `GET` | `/rules` | List rules in priority order |
| `DELETE` | `/rules/{id}` | Delete a rule |
| `GET` | `/accounts/{id}/analytics/summary` | Income, expenses and net for a period |
| `GET` | `/accounts/{id}/analytics/monthly` | Month-by-month totals |
| `GET` | `/accounts/{id}/analytics/categories` | Expense breakdown by category |
| `GET` | `/health` | Health check |

## Project layout

```
app/
  api/          HTTP routers and dependencies
  services/     Import parsing, categorization and analytics
  models.py     SQLAlchemy models
  schemas.py    Pydantic schemas
migrations/     Alembic migrations
tests/          Unit and API tests
```

## Roadmap

- Recurring payment and subscription detection
- Monthly budgets with overspending alerts
- Multi-currency reports with exchange rates
- Background imports with Celery and Redis
- Authentication and per-user data
- Spending anomaly detection
