# LedgerLens

LedgerLens is an asynchronous REST API for personal finance analytics. Upload CSV bank statements, let rules categorize transactions automatically, and get spending insights computed with pandas.

## Features

- Accounts with an ISO 4217 currency
- CSV statement import with column aliases, `,` or `;` delimiters, and European or US number formats
- Idempotent imports: re-uploading the same statement never creates duplicates, while genuinely repeated transactions on the same day are kept
- Rule-based categorization with priorities, applied on import and on demand
- Optional LLM categorization with strict output validation and a rule-based fallback
- Analytics: period summary, month-by-month totals with empty months filled in, and expense breakdown by category with shares
- Money stored as integer cents and returned as exact decimal strings

## Tech stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL, pandas, NumPy, httpx, any OpenAI-compatible LLM API, pytest, Ruff, Docker Compose, GitHub Actions.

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
pytest -m "not llm_live"
```

Tests run against an in-memory SQLite database, so no running PostgreSQL is needed.

## LLM categorization

When `LEDGERLENS_LLM_API_KEY` is set, imported and recategorized transactions are first sent to an OpenAI-compatible chat completions API. Model output is treated as untrusted input:

- The prompt lists a fixed set of categories, and the response must be a JSON object with exactly two keys, `category` and `confidence`.
- Every response is parsed with a strict Pydantic model: unknown keys, wrong types, out-of-range confidence and categories outside the fixed list are rejected.
- Requests use `temperature: 0` and JSON response format, run with a timeout and bounded concurrency, and repeated descriptions are sent only once per import.
- Invalid output, an unknown category, confidence below the threshold, a timeout or an API error falls back to the rule-based categorizer, so an import never fails because of the model.
- Import and recategorize responses report how many transactions the model categorized in `categorized_by_llm`.

Without an API key the service works exactly as before, using rules only.

| Variable | Default | Description |
| --- | --- | --- |
| `LEDGERLENS_LLM_API_KEY` | not set | Enables LLM categorization |
| `LEDGERLENS_LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint |
| `LEDGERLENS_LLM_MODEL` | `gpt-4o-mini` | Model name |
| `LEDGERLENS_LLM_TIMEOUT_SECONDS` | `10` | Timeout for one request |
| `LEDGERLENS_LLM_MIN_CONFIDENCE` | `0.7` | Answers below this confidence fall back to rules |
| `LEDGERLENS_LLM_CONCURRENCY` | `4` | Maximum parallel requests |

### Testing the LLM integration

- Unit tests use a fake client with no network access and cover valid answers, malformed JSON, extra keys, unknown categories, low confidence, timeouts and API errors.
- `tests/data/labeled_transactions.csv` is a labeled regression set. The offline test runs it through the full pipeline, and `pytest -m llm_live` runs it against the real model and fails when accuracy drops below 90%.
- The system prompt is pinned by hash, so changing it fails the test suite until the live evaluation is run again and the pin is updated.
- CI runs the live evaluation in a separate job when the `LEDGERLENS_LLM_API_KEY` repository secret is set, and skips it otherwise.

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
  llm/          OpenAI-compatible LLM client
  services/     Import parsing, rule and LLM categorization, analytics
  models.py     SQLAlchemy models
  schemas.py    Pydantic schemas
migrations/     Alembic migrations
tests/          Unit and API tests
```

## Roadmap

- Recurring payment and subscription detection
- Store the category source and let users correct LLM answers to grow the labeled set
- Monthly budgets with overspending alerts
- Multi-currency reports with exchange rates
- Background imports with Celery and Redis
- Authentication and per-user data
- Spending anomaly detection
