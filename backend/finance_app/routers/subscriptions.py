from datetime import date, timedelta
from collections import defaultdict
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.transaction import Transaction
from finance_app.models.subscription_item import SubscriptionStatus
from finance_app.auth.dependencies import get_current_user
from finance_app.services.analytics_engine import evaluate_recurring_subscription

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions & Bills"])


class SubscriptionToggleRequest(BaseModel):
    merchant_key: str = Field(..., min_length=1, max_length=120)
    display_name: str = Field(..., min_length=1, max_length=150)
    status: str = Field(..., pattern="^(active|canceled_sim)$")
    category_name: Optional[str] = "Subscriptions"
    custom_amount: Optional[float] = Field(None, gt=0)


class CustomSubscriptionCreate(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=150)
    amount: float = Field(..., gt=0)
    category_name: str = Field(default="Subscriptions", max_length=80)
    billing_day: int = Field(default=1, ge=1, le=28)


def _merchant_key(desc: str) -> str:
    words = desc.strip().lower().split()
    return " ".join(words[:2]) if len(words) >= 2 else desc.strip().lower()


def build_subscription_manager(user_id: int, db: Session) -> dict:
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).order_by(Transaction.date.desc()).all()

    statuses = {
        s.merchant_key: s
        for s in db.query(SubscriptionStatus).filter(SubscriptionStatus.user_id == user_id).all()
    }

    groups: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        groups[_merchant_key(t.description)].append(t)

    today = date.today()
    items = []
    seen_keys = set()

    for m_key, txs in groups.items():
        evaluated = evaluate_recurring_subscription(txs)
        if not evaluated:
            continue

        ordered = evaluated["ordered_txs"]
        latest = ordered[0]
        amt = evaluated["amount"]

        seen_keys.add(m_key)
        st = statuses.get(m_key)
        current_status = st.status if st else "active"

        # Price hike check vs prior charge (ordered newest -> oldest)
        price_hike = False
        price_delta = 0.0
        if len(ordered) >= 2:
            prev_amt = round(ordered[1].amount, 2)
            if amt > prev_amt + 0.5:
                price_hike = True
                price_delta = round(amt - prev_amt, 2)

        next_renewal = evaluated["next_expected_date"]
        days_until = (next_renewal - today).days

        items.append({
            "merchant_key": m_key,
            "merchant": evaluated["merchant"],
            "category": evaluated["category"],
            "amount": amt,
            "annual_cost": round(amt * 12.0, 2),
            "billing_cycle": evaluated["billing_cycle"],
            "latest_charge_date": evaluated["latest_charge_date"].strftime("%Y-%m-%d"),
            "next_expected_date": next_renewal.strftime("%b %d, %Y"),
            "days_until_renewal": days_until,
            "charge_count": evaluated["charge_count"],
            "price_hike": price_hike,
            "price_delta": price_delta,
            "status": current_status,
            "is_custom": False,
        })

    # Include user-added custom recurring items not derived from tx history
    for m_key, st in statuses.items():
        if m_key not in seen_keys and st.custom_amount:
            amt = round(st.custom_amount, 2)
            # Next renewal based on billing_day
            candidate = date(today.year, today.month, min(st.billing_day, 28))
            if candidate < today:
                next_m = today.month + 1 if today.month < 12 else 1
                next_y = today.year if today.month < 12 else today.year + 1
                candidate = date(next_y, next_m, min(st.billing_day, 28))
            items.append({
                "merchant_key": m_key,
                "merchant": st.display_name,
                "category": st.category_name,
                "amount": amt,
                "annual_cost": round(amt * 12.0, 2),
                "billing_cycle": "Monthly",
                "latest_charge_date": "Tracked Manual Bill",
                "next_expected_date": candidate.strftime("%b %d, %Y"),
                "days_until_renewal": (candidate - today).days,
                "charge_count": 0,
                "price_hike": False,
                "price_delta": 0.0,
                "status": st.status,
                "is_custom": True,
            })

    items.sort(key=lambda x: (x["status"] == "canceled_sim", -x["amount"]))

    active_monthly = round(sum(i["amount"] for i in items if i["status"] == "active"), 2)
    canceled_monthly = round(sum(i["amount"] for i in items if i["status"] == "canceled_sim"), 2)

    return {
        "subscriptions": items,
        "active_count": sum(1 for i in items if i["status"] == "active"),
        "canceled_sim_count": sum(1 for i in items if i["status"] == "canceled_sim"),
        "active_monthly_total": active_monthly,
        "active_annual_total": round(active_monthly * 12.0, 2),
        "simulated_monthly_savings": canceled_monthly,
        "simulated_annual_savings": round(canceled_monthly * 12.0, 2),
    }


@router.get("")
def list_subscriptions_manager(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns full recurring bills & subscriptions tracker with Keep/Cancel savings math."""
    return build_subscription_manager(user_id=current_user.id, db=db)


@router.post("/toggle")
def toggle_subscription_status(
    payload: SubscriptionToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggles a subscription between 'active' and 'canceled_sim' to simulate savings."""
    key = payload.merchant_key.strip().lower()
    existing = db.query(SubscriptionStatus).filter(
        SubscriptionStatus.user_id == current_user.id,
        SubscriptionStatus.merchant_key == key,
    ).first()

    if existing:
        existing.status = payload.status
        existing.display_name = payload.display_name
    else:
        db.add(
            SubscriptionStatus(
                user_id=current_user.id,
                merchant_key=key,
                display_name=payload.display_name,
                category_name=payload.category_name or "Subscriptions",
                status=payload.status,
                custom_amount=payload.custom_amount,
            )
        )
    db.commit()
    return build_subscription_manager(user_id=current_user.id, db=db)


@router.post("/custom", status_code=status.HTTP_201_CREATED)
def add_custom_subscription(
    payload: CustomSubscriptionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Adds a manually tracked recurring bill or subscription."""
    key = _merchant_key(payload.display_name)
    existing = db.query(SubscriptionStatus).filter(
        SubscriptionStatus.user_id == current_user.id,
        SubscriptionStatus.merchant_key == key,
    ).first()

    if existing:
        existing.display_name = payload.display_name.strip()
        existing.custom_amount = round(payload.amount, 2)
        existing.category_name = payload.category_name
        existing.billing_day = payload.billing_day
        existing.status = "active"
    else:
        db.add(
            SubscriptionStatus(
                user_id=current_user.id,
                merchant_key=key,
                display_name=payload.display_name.strip(),
                category_name=payload.category_name,
                custom_amount=round(payload.amount, 2),
                billing_day=payload.billing_day,
                status="active",
            )
        )
    db.commit()
    return build_subscription_manager(user_id=current_user.id, db=db)
