from pydantic import BaseModel, constr
from typing import Optional, List

class BrandChannelNdcConfig(BaseModel):
    ndc: constr(min_length=11, max_length=11)
    min_ds: Optional[int]
    max_ds: Optional[int]
    min_quantity: Optional[float]
    max_quantity: Optional[float]
    default_quantity: Optional[float]
    min_age: Optional[int]
    max_age: Optional[int]
    payout_type: str
    payout_price: int
    gender_restriction: Optional[str]
    state_restriction: Optional[str]
    priority: int
    target_admin_fee: Optional[int]
    min_price_per_unit: Optional[float]


class ConfigList(BaseModel):
    configs: List[BrandChannelNdcConfig]
