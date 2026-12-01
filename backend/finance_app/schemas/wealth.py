from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AccountItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    kind: str = Field(..., pattern="^(asset|debt)$")
    category: str = Field(default="Cash", max_length=50)
    balance: float = Field(..., ge=0)
    apr: float = Field(default=0.0, ge=0, le=100)
    min_payment: float = Field(default=0.0, ge=0)


class AccountItemUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    category: Optional[str] = Field(None, max_length=50)
    balance: Optional[float] = Field(None, ge=0)
    apr: Optional[float] = Field(None, ge=0, le=100)
    min_payment: Optional[float] = Field(None, ge=0)


class AccountItemResponse(BaseModel):
    id: int
    user_id: int
    name: str
    kind: str
    category: str
    balance: float
    apr: float
    min_payment: float
    updated_at: datetime

    class Config:
        from_attributes = True


class PayoffStrategyResult(BaseModel):
    strategy: str
    months_to_debt_free: int
    total_interest_paid: float
    interest_saved_vs_minimum: float
    payoff_order: List[str]


class WealthSummaryResponse(BaseModel):
    total_assets: float
    total_debt: float
    net_worth: float
    debt_to_asset_ratio_pct: float
    extra_monthly_payment: float
    items: List[AccountItemResponse]
    minimum_only: PayoffStrategyResult
    avalanche: PayoffStrategyResult
    snowball: PayoffStrategyResult
    recommended_strategy: str
