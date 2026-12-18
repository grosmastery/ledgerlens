import hashlib
import io
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pandas as pd

COLUMN_ALIASES: dict[str, frozenset[str]] = {
    "date": frozenset(
        {"date", "booked_on", "booking_date", "transaction_date", "posted", "posted_date"}
    ),
    "description": frozenset({"description", "details", "memo", "narrative", "payee", "merchant"}),
    "amount": frozenset({"amount", "sum", "value"}),
}
REQUIRED_COLUMNS = ("date", "amount")


class StatementError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ParsedTransaction:
    booked_on: date
    description: str
    amount_cents: int
    fingerprint: str


def parse_statement(content: bytes, *, day_first: bool = False) -> list[ParsedTransaction]:
    frame = _read_csv(content)
    frame = _normalize_columns(frame)
    frame = frame.dropna(how="all")
    if frame.empty:
        return []

    descriptions = frame["description"].fillna("").astype(str).str.strip().str.slice(0, 500)
    dates = pd.to_datetime(
        frame["date"].astype(str).str.strip(), errors="coerce", dayfirst=day_first, format="mixed"
    )
    cents = frame["amount"].map(parse_amount_cents)

    invalid = dates.isna() | cents.isna()
    if invalid.any():
        rows = ", ".join(str(index + 2) for index in frame.index[invalid][:5])
        raise StatementError(f"invalid date or amount in rows: {rows}")

    parsed = pd.DataFrame(
        {
            "booked_on": dates.dt.date,
            "description": descriptions,
            "amount_cents": cents.astype("int64"),
        }
    )
    parsed["occurrence"] = parsed.groupby(
        ["booked_on", "description", "amount_cents"], sort=False
    ).cumcount()

    return [
        ParsedTransaction(
            booked_on=row.booked_on,
            description=row.description,
            amount_cents=int(row.amount_cents),
            fingerprint=fingerprint(
                row.booked_on, row.description, int(row.amount_cents), int(row.occurrence)
            ),
        )
        for row in parsed.itertuples(index=False)
    ]


def parse_amount_cents(raw: object) -> int | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip().replace("\u00a0", "").replace(" ", "")
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    cents = int((value * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -abs(cents) if negative else cents


def fingerprint(booked_on: date, description: str, amount_cents: int, occurrence: int) -> str:
    key = f"{booked_on.isoformat()}|{description.casefold()}|{amount_cents}|{occurrence}"
    return hashlib.sha256(key.encode()).hexdigest()


def _read_csv(content: bytes) -> pd.DataFrame:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise StatementError("statement must be UTF-8 encoded") from exc
    if not text.strip():
        raise StatementError("statement is empty")
    try:
        return pd.read_csv(
            io.StringIO(text), sep=None, engine="python", dtype=str, skip_blank_lines=True
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise StatementError("statement is not a readable CSV file") from exc


def _normalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    mapping: dict[str, str] = {}
    for column in frame.columns:
        name = str(column).strip().lower().replace(" ", "_")
        for target, aliases in COLUMN_ALIASES.items():
            if name in aliases and target not in mapping.values():
                mapping[column] = target
                break

    missing = [column for column in REQUIRED_COLUMNS if column not in mapping.values()]
    if missing:
        raise StatementError(f"missing required columns: {', '.join(missing)}")

    frame = frame[list(mapping)].rename(columns=mapping)
    if "description" not in frame.columns:
        frame = frame.assign(description="")
    return frame
