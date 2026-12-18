from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    currency: str = Field(min_length=3, max_length=3)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        if not value.isalpha():
            raise ValueError("currency must be a three-letter ISO 4217 code")
        return value.upper()


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    currency: str
    created_at: datetime


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    booked_on: date
    description: str
    amount: Decimal
    category: str | None


class TransactionPage(BaseModel):
    total: int
    items: list[TransactionRead]


class ImportResult(BaseModel):
    received: int
    imported: int
    duplicates: int
    categorized: int
    categorized_by_llm: int


class RuleCreate(BaseModel):
    pattern: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    priority: int = Field(default=100, ge=0, le=10_000)

    @field_validator("pattern", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("value must not be blank")
        return stripped

    @field_validator("category")
    @classmethod
    def lower_category(cls, value: str) -> str:
        return value.lower()


class RuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pattern: str
    category: str
    priority: int


class RecategorizeResult(BaseModel):
    updated: int
    categorized_by_llm: int


class Summary(BaseModel):
    transactions: int
    income: Decimal
    expenses: Decimal
    net: Decimal
    first_date: date | None
    last_date: date | None


class MonthlyRow(BaseModel):
    month: str
    income: Decimal
    expenses: Decimal
    net: Decimal


class CategoryRow(BaseModel):
    category: str
    total: Decimal
    share: float
    transactions: int
