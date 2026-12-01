import calendar
from datetime import date
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.budget import Budget
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.budget import BudgetUpsert, BudgetStatusItem, BudgetDashboardResponse

router = APIRouter(prefix="/budgets", tags=["Budgets & Alerts"])


def _compute_budget_dashboard(user_id: int, db: Session) -> BudgetDashboardResponse:
    budgets = db.query(Budget).filter(Budget.user_id == user_id).all()
    txs = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).all()

    today = date.today()
    if txs:
        latest = max(t.date for t in txs)
        ref_year, ref_month = latest.year, latest.month
    else:
        ref_year, ref_month = today.year, today.month

    days_in_month = calendar.monthrange(ref_year, ref_month)[1]
    if ref_year == today.year and ref_month == today.month:
        days_elapsed = max(1, today.day)
    else:
        # Reference month from statement data: use latest day present in that month
        month_days = [t.date.day for t in txs if t.date.year == ref_year and t.date.month == ref_month]
        days_elapsed = max(1, max(month_days) if month_days else days_in_month)

    spend_by_cat: dict[int, float] = defaultdict(float)
    for t in txs:
        if t.date.year == ref_year and t.date.month == ref_month and t.category_id:
            spend_by_cat[t.category_id] += t.amount

    items: list[BudgetStatusItem] = []
    total_budgeted = 0.0
    total_spent = 0.0
    alerts_count = 0

    for b in budgets:
        cat = b.category
        cat_name = cat.name if cat else "Category"
        cat_color = cat.color if cat else "#4F46E5"

        spent = round(spend_by_cat.get(b.category_id, 0.0), 2)
        limit = round(b.monthly_limit, 2)
        remaining = round(limit - spent, 2)
        util_pct = round((spent / limit * 100.0) if limit > 0 else 0.0, 1)

        daily_burn = round(spent / days_elapsed, 2) if days_elapsed > 0 else 0.0
        projected_end = round(daily_burn * days_in_month, 2)

        overspend_day = None
        if daily_burn > 0 and spent < limit:
            day_hit = int(limit / daily_burn) + 1
            if day_hit <= days_in_month:
                overspend_day = day_hit

        if util_pct >= 100.0:
            alert_level = "exceeded"
            alerts_count += 1
            pace_msg = f"Over monthly cap by {abs(remaining):.2f}! Immediate trim needed."
        elif util_pct >= (b.alert_threshold * 100.0) or (overspend_day is not None):
            alert_level = "warning"
            alerts_count += 1
            if overspend_day is not None:
                pace_msg = f"At ${daily_burn:.2f}/day pace, you will exceed this cap around day {overspend_day}."
            else:
                pace_msg = f"Reached {util_pct:.1f}% of monthly limit."
        else:
            alert_level = "ok"
            pace_msg = f"On pace (${daily_burn:.2f}/day -> projected ${projected_end:.2f} by month end)."

        total_budgeted += limit
        total_spent += spent

        items.append(
            BudgetStatusItem(
                id=b.id,
                category_id=b.category_id,
                category_name=cat_name,
                category_color=cat_color,
                monthly_limit=limit,
                alert_threshold=b.alert_threshold,
                current_spend=spent,
                remaining=remaining,
                utilization_pct=util_pct,
                daily_burn_rate=daily_burn,
                projected_month_end=projected_end,
                projected_overspend_day=overspend_day,
                alert_level=alert_level,
                pace_message=pace_msg,
                updated_at=b.updated_at,
            )
        )

    items.sort(key=lambda x: x.utilization_pct, reverse=True)
    month_label = date(ref_year, ref_month, 1).strftime("%B %Y")

    return BudgetDashboardResponse(
        month_label=month_label,
        days_elapsed=days_elapsed,
        days_in_month=days_in_month,
        total_budgeted=round(total_budgeted, 2),
        total_spent_in_budgets=round(total_spent, 2),
        alerts_count=alerts_count,
        budgets=items,
    )


@router.get("", response_model=BudgetDashboardResponse)
def get_budgets_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns monthly category budgets, live spend progress, and burn-rate alerts."""
    return _compute_budget_dashboard(user_id=current_user.id, db=db)


@router.post("", response_model=BudgetDashboardResponse, status_code=status.HTTP_201_CREATED)
def upsert_budget(
    payload: BudgetUpsert,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates or updates a monthly spending cap for an expense category."""
    cat = db.query(Category).filter(
        Category.id == payload.category_id,
        (Category.user_id == current_user.id) | (Category.user_id == None),
    ).first()
    if not cat:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category selected.")

    existing = db.query(Budget).filter(
        Budget.user_id == current_user.id,
        Budget.category_id == payload.category_id,
    ).first()

    if existing:
        existing.monthly_limit = round(payload.monthly_limit, 2)
        existing.alert_threshold = payload.alert_threshold
    else:
        db.add(
            Budget(
                user_id=current_user.id,
                category_id=payload.category_id,
                monthly_limit=round(payload.monthly_limit, 2),
                alert_threshold=payload.alert_threshold,
            )
        )
    db.commit()
    return _compute_budget_dashboard(user_id=current_user.id, db=db)


@router.delete("/{budget_id}")
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a category budget."""
    budget = db.query(Budget).filter(
        Budget.id == budget_id,
        Budget.user_id == current_user.id,
    ).first()
    if not budget:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found.")
    db.delete(budget)
    db.commit()
    return {"message": "Budget removed.", "id": budget_id}
