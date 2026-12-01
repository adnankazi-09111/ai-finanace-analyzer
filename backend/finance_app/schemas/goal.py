from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field

class GoalCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=100)
    target_amount: float = Field(..., gt=0)
    current_amount: Optional[float] = Field(default=0.0, ge=0)
    target_date: Optional[date] = None
    category: Optional[str] = "General"
    icon: Optional[str] = "target"
    color: Optional[str] = "#4F46E5"

class GoalUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=100)
    target_amount: Optional[float] = Field(None, gt=0)
    current_amount: Optional[float] = Field(None, ge=0)
    target_date: Optional[date] = None
    category: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None

class GoalResponse(BaseModel):
    id: int
    user_id: int
    title: str
    target_amount: float
    current_amount: float
    progress_percentage: float
    target_date: Optional[date] = None
    category: str
    icon: str
    color: str
    projected_completion_date: Optional[str] = None
    months_remaining: Optional[float] = None
    on_track_status: str  # 'ahead', 'on_track', 'behind', 'completed'
    created_at: datetime

    class Config:
        from_attributes = True
