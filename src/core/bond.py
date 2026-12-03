"""The Bond term sheet: the fixed facts that define a bond."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.core.conventions import DayCount
from src.core.numeric import to_decimal
from src.core.schedule import Frequency


@dataclass(frozen=True)
class Bond:
    face: Decimal
    coupon_rate: Decimal      # annual rate as a fraction, e.g. 0.065 for 6.5%
    maturity: date
    frequency: Frequency
    day_count: DayCount

    def __post_init__(self):
        object.__setattr__(self, "face", to_decimal(self.face))
        object.__setattr__(self, "coupon_rate", to_decimal(self.coupon_rate))
        if self.face <= 0:
            raise ValueError("face value must be positive")
        if not (0 <= self.coupon_rate <= 1):
            raise ValueError("coupon_rate must be between 0 and 1 (e.g. 0.065 for 6.5%)")