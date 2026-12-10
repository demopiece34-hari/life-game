from datetime import date
from utils.calculations import current_streak, completion_rate


def test_streak_grace_when_today_not_logged():
    today = date(2026,12,6)
    active = {"2026-12-05", "2026-12-04", "2026-12-03"}
    assert current_streak(active, today) == 3


def test_streak_zero_after_gap():
    assert current_streak({"2026-12-04", "2026-12-02"}, date(2026,12,6)) == 0


def test_completion_rate_no_divide_by_zero():
    assert completion_rate(2,4) == 50
    assert completion_rate(0,0) == 0
