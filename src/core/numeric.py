"""Shared numeric helpers. All reference-engine maths uses Decimal at this precision."""
from decimal import Decimal
from fractions import Fraction

PRECISION = 50  # significant digits used by the reference (exact-style) engine


def to_decimal(value) -> Decimal:
    """Convert int / str / Decimal / Fraction to Decimal. Floats are accepted via str()."""
    if isinstance(value, Fraction):
        return Decimal(value.numerator) / Decimal(value.denominator)
    d = value if isinstance(value, Decimal) else Decimal(str(value))
    if not d.is_finite():
        raise ValueError(f"value must be finite, got {value!r}")
    return d