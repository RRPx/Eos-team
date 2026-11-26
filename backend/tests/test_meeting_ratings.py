
import pytest

from app.rules.meetings import meeting_rating_average


def test_seeded_mt1():
    assert meeting_rating_average([8, 9, 7]) == 8.0


def test_seeded_mt2_half_up():
    assert meeting_rating_average([8, 9, 8, 8]) == 8.3


def test_no_ratings_returns_none():
    assert meeting_rating_average([]) is None


def test_single_rating():
    assert meeting_rating_average([10]) == 10.0


def test_half_up_boundary():
    assert meeting_rating_average([8, 9]) == 8.5


@pytest.mark.parametrize("ratings", [
    [0],
    [11],
    [True],
    [8.5],
])
def test_invalid_ratings(ratings):
    with pytest.raises(ValueError):
        meeting_rating_average(ratings)
