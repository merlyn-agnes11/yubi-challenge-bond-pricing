"""Test-only setup: do the test's own Decimal arithmetic at high precision."""
from decimal import getcontext

import pytest


@pytest.fixture(autouse=True)
def high_precision_for_test_arithmetic():
    ctx = getcontext()
    old = ctx.prec
    ctx.prec = 60
    yield
    ctx.prec = old