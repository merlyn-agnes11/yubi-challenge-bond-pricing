from datetime import date, timedelta

from hypothesis import given, strategies as st

from src.core.conventions import DayCount, year_fraction

dates = st.dates(min_value=date(1990, 1, 1), max_value=date(2100, 12, 31))
ADDITIVE = [DayCount.ACT_360, DayCount.ACT_365F, DayCount.ACT_ACT_ISDA]


@given(dates, st.integers(0, 4000), st.integers(0, 4000), st.sampled_from(ADDITIVE))
def test_year_fraction_is_additive(a, n1, n2, conv):
    b = a + timedelta(days=n1)
    c = b + timedelta(days=n2)
    assert year_fraction(a, b, conv) + year_fraction(b, c, conv) == year_fraction(a, c, conv)


@given(dates, st.integers(0, 4000), st.sampled_from(list(DayCount)))
def test_year_fraction_never_negative(a, n, conv):
    assert year_fraction(a, a + timedelta(days=n), conv) >= 0


@given(dates, st.sampled_from(list(DayCount)))
def test_one_calendar_year_is_about_one(a, conv):
    # ACT/360 gives 365/360 or 366/360, so allow up to 2% above or below 1.
    try:
        b = a.replace(year=a.year + 1)
    except ValueError:  # 29 Feb has no equivalent next year
        return
    assert abs(float(year_fraction(a, b, conv)) - 1) < 0.02