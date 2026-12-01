from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class BudgetUpsert(BaseModel):
    category_id: int
    monthly_limit: float = Field(..., gt=0)
    alert_threshold: float = Field(default=0.80, ge=0.1, le=1.0)


class BudgetStatusItem(BaseModel):
    id: int
    category_id: int
    category_name: str
    category_color: str
    monthly_limit: float
    alert_threshold: float
    current_spend: float
    remaining: float
    utilization_pct: float
    daily_burn_rate: float
    projected_month_end: float
    projected_overspend_day: Optional[int] = None
    alert_level: str  # 'ok', 'warning', 'exceeded'
    pace_message: str
    updated_at: datetime


class BudgetDashboardResponse(BaseModel):
    month_label: str
    days_elapsed: int
    days_in_month: int
    total_budgeted: float
    total_spent_in_budgets: float
    alerts_count: int
    budgets: List[BudgetStatusItem]
