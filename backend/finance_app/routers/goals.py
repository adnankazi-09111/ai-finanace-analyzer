import math
from datetime import date, timedelta
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.goal import Goal
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.goal import GoalCreate, GoalUpdate, GoalResponse
from finance_app.services.analytics_engine import get_dashboard_summary

router = APIRouter(prefix="/goals", tags=["Financial Goals"])

def _calculate_goal_metrics(goal: Goal, monthly_savings_velocity: float) -> dict:
    """Calculates progress %, remaining months, and projected completion date."""
    progress = (goal.current_amount / goal.target_amount * 100) if goal.target_amount > 0 else 0.0
    progress = min(100.0, round(progress, 1))

    if goal.current_amount >= goal.target_amount:
        return {
            "progress_percentage": 100.0,
            "projected_completion_date": "Completed",
            "months_remaining": 0.0,
            "on_track_status": "completed"
        }

    remaining_amount = goal.target_amount - goal.current_amount
    today = date.today()

    if monthly_savings_velocity <= 0:
        return {
            "progress_percentage": progress,
            "projected_completion_date": "Requires Positive Net Savings",
            "months_remaining": None,
            "on_track_status": "behind"
        }

    months_needed = remaining_amount / monthly_savings_velocity
    days_needed = int(months_needed * 30.4)
    projected_date = today + timedelta(days=days_needed)
    projected_str = projected_date.strftime("%b %Y")

    status = "on_track"
    if goal.target_date:
        if projected_date <= goal.target_date:
            status = "ahead" if (goal.target_date - projected_date).days > 60 else "on_track"
        else:
            status = "behind"

    return {
        "progress_percentage": progress,
        "projected_completion_date": projected_str,
        "months_remaining": round(months_needed, 1),
        "on_track_status": status
    }

def _format_goal(goal: Goal, velocity: float) -> dict:
    metrics = _calculate_goal_metrics(goal, velocity)
    return {
        "id": goal.id,
        "user_id": goal.user_id,
        "title": goal.title,
        "target_amount": goal.target_amount,
        "current_amount": goal.current_amount,
        "progress_percentage": metrics["progress_percentage"],
        "target_date": goal.target_date,
        "category": goal.category,
        "icon": goal.icon,
        "color": goal.color,
        "projected_completion_date": metrics["projected_completion_date"],
        "months_remaining": metrics["months_remaining"],
        "on_track_status": metrics["on_track_status"],
        "created_at": goal.created_at
    }

@router.get("", response_model=List[GoalResponse])
def list_goals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lists all financial goals with real-time velocity-based projections."""
    summary = get_dashboard_summary(user=current_user, db=db)
    velocity = max(summary.current_month_savings, 0.0) if summary.current_month_savings > 0 else (summary.net_savings / max(1, summary.transaction_count // 10))

    goals = db.query(Goal).filter(Goal.user_id == current_user.id).order_by(Goal.created_at.asc()).all()
    return [_format_goal(g, velocity) for g in goals]

@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    goal_data: GoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Creates a new financial savings target."""
    new_goal = Goal(
        user_id=current_user.id,
        title=goal_data.title.strip(),
        target_amount=round(goal_data.target_amount, 2),
        current_amount=round(goal_data.current_amount or 0.0, 2),
        target_date=goal_data.target_date,
        category=goal_data.category or "General",
        icon=goal_data.icon or "target",
        color=goal_data.color or "#4F46E5"
    )
    db.add(new_goal)
    db.commit()
    db.refresh(new_goal)

    summary = get_dashboard_summary(user=current_user, db=db)
    velocity = max(summary.current_month_savings, 0.0)
    return _format_goal(new_goal, velocity)

@router.put("/{goal_id}", response_model=GoalResponse)
def update_goal(
    goal_id: int,
    goal_data: GoalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Updates a savings goal or adds funds to current progress."""
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found.")

    if goal_data.title is not None:
        goal.title = goal_data.title.strip()
    if goal_data.target_amount is not None:
        goal.target_amount = round(goal_data.target_amount, 2)
    if goal_data.current_amount is not None:
        goal.current_amount = round(goal_data.current_amount, 2)
    if goal_data.target_date is not None:
        goal.target_date = goal_data.target_date
    if goal_data.category is not None:
        goal.category = goal_data.category
    if goal_data.icon is not None:
        goal.icon = goal_data.icon
    if goal_data.color is not None:
        goal.color = goal_data.color

    db.commit()
    db.refresh(goal)

    summary = get_dashboard_summary(user=current_user, db=db)
    velocity = max(summary.current_month_savings, 0.0)
    return _format_goal(goal, velocity)

@router.delete("/{goal_id}")
def delete_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Deletes a savings goal."""
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found.")

    db.delete(goal)
    db.commit()
    return {"message": "Goal deleted successfully.", "id": goal_id}
