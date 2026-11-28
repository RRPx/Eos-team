
from decimal import Decimal
from typing import Iterable

from app.rules.rounding import round_half_up


def meeting_rating_average(
    ratings: Iterable[int],
) -> float | None:
    """
    Average submitted ratings to one decimal, half up.

    An empty collection means no meeting rating.
    """

    values = list(ratings)

    if not values:
        return None

    if any(
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 1 <= value <= 10
        for value in values
    ):
        raise ValueError("Ratings must be integers from 1 to 10")

    exact_average = (
        sum(Decimal(value) for value in values)
        / Decimal(len(values))
    )

    rounded = round_half_up(
        exact_average,
        decimal_places=1,
    )

    return float(rounded)
