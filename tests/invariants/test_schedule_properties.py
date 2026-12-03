from datetime import date, timedelta

from hypothesis import given, strategies as st

from src.core.schedule import Frequency, build_schedule

settle = st.dates(min_value=date(1995, 1, 1), max_value=date(2060, 12, 31))
freq = st.sampled_from(list(Frequency))


@given(settle, st.integers(1, 15000), freq)
def test_schedule_invariants(s, days_ahead, f):
    maturity = s + timedelta(days=days_ahead)
    sch = build_schedule(s, maturity, f)
    dates = sch.payment_dates
    months = 12 // f.value
    assert dates[-1] == maturity
    assert sch.previous_coupon <= s < dates[0]
    assert all(a < b for a, b in zip(dates, dates[1:]))
    chain = (sch.previous_coupon,) + dates
    for a, b in zip(chain, chain[1:]):
        assert 28 * months <= (b - a).days <= 31 * months