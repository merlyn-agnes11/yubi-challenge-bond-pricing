"""Request validation (Pydantic). Anything malformed is rejected with HTTP 422 before it reaches the engines."""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.core.bond import Bond
from src.core.conventions import DayCount
from src.core.schedule import Frequency
from src.services.pricing_service import MAX_BATCH


class BondSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    face: Decimal = Field(gt=0)
    coupon_rate: Decimal = Field(ge=0, le=1, description="annual rate as a fraction, 0.065 = 6.5%")
    maturity: date
    frequency: Frequency
    day_count: DayCount

    def to_bond(self) -> Bond:
        return Bond(self.face, self.coupon_rate, self.maturity, self.frequency, self.day_count)


class PriceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    bond: BondSpec
    settlement: date
    yield_rate: Decimal = Field(alias="yield", description="annual yield as a fraction")


class YieldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bond: BondSpec
    settlement: date
    clean_price: Decimal


class BatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    bond: BondSpec
    settlement: date
    yield_rate: Decimal = Field(alias="yield")


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engine: Literal["fast", "reference"] = "fast"
    items: list[BatchItem] = Field(min_length=1, max_length=MAX_BATCH)