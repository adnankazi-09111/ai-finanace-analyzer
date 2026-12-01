from typing import List, Optional
from pydantic import BaseModel

class DashboardSummary(BaseModel):
    total_income: float
    total_expenses: float
    net_savings: float
    savings_rate_percentage: float
    current_month_income: float
    current_month_expenses: float
    current_month_savings: float
    mom_income_change_pct: Optional[float] = None
    mom_expense_change_pct: Optional[float] = None
    transaction_count: int
    currency: str

class CategoryBreakdownItem(BaseModel):
    category_id: Optional[int]
    category_name: str
    category_color: str
    category_icon: str
    total_amount: float
    percentage_of_total: float
    transaction_count: int

class MonthlyCashFlowItem(BaseModel):
    month_year: str  # Format: "YYYY-MM" (e.g. "2026-10")
    month_label: str  # Format: "Oct 2026"
    total_income: float
    total_expense: float
    net_savings: float

class DailySpendingItem(BaseModel):
    date: str  # Format: "YYYY-MM-DD"
    amount: float
