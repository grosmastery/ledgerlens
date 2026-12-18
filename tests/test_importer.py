from datetime import date

import pytest

from app.services.importer import StatementError, parse_amount_cents, parse_statement


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12.50", 1250),
        ("-12.50", -1250),
        ("1,234.56", 123456),
        ("1.234,56", 123456),
        ("-54,3", -5430),
        ("1 000.00", 100000),
        ("(15.00)", -1500),
        ("0.005", 1),
        ("abc", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_amount_cents(raw: object, expected: int | None) -> None:
    assert parse_amount_cents(raw) == expected


def test_parse_statement_with_aliases_and_semicolons() -> None:
    content = b"Booking Date;Payee;Sum\n03/02/2026;Coffee;-3,20\n"
    [item] = parse_statement(content, day_first=True)
    assert item.booked_on == date(2026, 2, 3)
    assert item.description == "Coffee"
    assert item.amount_cents == -320


def test_identical_rows_get_distinct_fingerprints() -> None:
    content = b"date,description,amount\n2026-01-01,Tea,-2\n2026-01-01,Tea,-2\n"
    first, second = parse_statement(content)
    assert first.fingerprint != second.fingerprint


def test_description_is_optional() -> None:
    [item] = parse_statement(b"date,amount\n2026-01-01,10\n")
    assert item.description == ""


def test_missing_columns_raise() -> None:
    with pytest.raises(StatementError, match="amount"):
        parse_statement(b"date,description\n2026-01-01,Tea\n")


def test_invalid_rows_are_reported() -> None:
    with pytest.raises(StatementError, match="rows: 3"):
        parse_statement(b"date,amount\n2026-01-01,10\nnot-a-date,5\n")


def test_empty_statement_raises() -> None:
    with pytest.raises(StatementError):
        parse_statement(b"")
