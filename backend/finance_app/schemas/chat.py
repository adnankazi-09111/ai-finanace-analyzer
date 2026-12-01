from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class InsightItem(BaseModel):
    type: str  # 'warning', 'opportunity', 'achievement', 'tip'
    title: str
    description: str
    metric: Optional[str] = None
    actionable_recommendation: str

class FinancialInsightsResponse(BaseModel):
    executive_summary: str
    health_score: int  # 0 to 100
    health_grade: str  # 'A', 'B', 'C', 'D'
    top_spending_category: str
    top_spending_amount: float
    potential_monthly_savings: float
    insights: List[InsightItem]

class ChatQueryRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)

class ChatQueryResponse(BaseModel):
    reply: str
    intent: str
    context_data: Dict[str, Any]
    suggested_followups: List[str]
