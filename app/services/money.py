from decimal import Decimal


def cents_to_money(cents: int) -> Decimal:
    return Decimal(int(cents)).scaleb(-2)
