
from decimal import Decimal, ROUND_HALF_UP


def round_half_up(
    value: Decimal,
    decimal_places: int = 0,
) -> Decimal:
    """Round using the assessment's ROUND_HALF_UP rule."""
    if decimal_places < 0:
        raise ValueError("decimal_places cannot be negative")

    quantum = Decimal("1").scaleb(-decimal_places)

    return value.quantize(
        quantum,
        rounding=ROUND_HALF_UP,
    )
