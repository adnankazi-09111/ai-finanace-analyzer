from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.wealth import AccountItem
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.wealth import (
    AccountItemCreate,
    AccountItemUpdate,
    AccountItemResponse,
    PayoffStrategyResult,
    WealthSummaryResponse,
)

router = APIRouter(prefix="/wealth", tags=["Net Worth & Debt Payoff"])


def _simulate_payoff(
    debts: List[AccountItem],
    strategy: str,
    extra_monthly: float,
) -> dict:
    """
    Simulates month-by-month debt payoff for 'minimum', 'avalanche' (highest APR),
    or 'snowball' (lowest balance). Capped at 360 months (30 years).
    """
    active = [
        {
            "name": d.name,
            "balance": float(d.balance),
            "apr": float(d.apr or 0.0),
            "min_payment": max(float(d.min_payment or 0.0), min(float(d.balance), 25.0)),
        }
        for d in debts
        if d.balance > 0
    ]

    if not active:
        return {
            "strategy": strategy,
            "months_to_debt_free": 0,
            "total_interest_paid": 0.0,
            "payoff_order": [],
        }

    def sort_key(item: dict):
        if strategy == "avalanche":
            return (-item["apr"], item["balance"])
        if strategy == "snowball":
            return (item["balance"], -item["apr"])
        return (item["name"],)

    months = 0
    total_interest = 0.0
    payoff_order: List[str] = []

    while any(d["balance"] > 0.01 for d in active) and months < 360:
        months += 1
        # 1. Accrue monthly interest
        for d in active:
            if d["balance"] > 0.01:
                interest = d["balance"] * (d["apr"] / 100.0 / 12.0)
                d["balance"] += interest
                total_interest += interest

        # 2. Pay minimum on every remaining debt
        freed_extra = extra_monthly if strategy != "minimum" else 0.0
        for d in active:
            if d["balance"] <= 0.01:
                # Snowball/Avalanche roll-over: already paid debts keep contributing if we wanted fixed pool,
                # keeping logic simple and intuitive via extra_monthly + freed minimums:
                if strategy != "minimum":
                    freed_extra += d["min_payment"]
                continue
            pay = min(d["balance"], d["min_payment"])
            d["balance"] -= pay
            if d["balance"] <= 0.01 and d["name"] not in payoff_order:
                d["balance"] = 0.0
                payoff_order.append(d["name"])

        # 3. Apply extra pool to highest-priority target debt
        if freed_extra > 0:
            remaining = [d for d in active if d["balance"] > 0.01]
            remaining.sort(key=sort_key)
            for target in remaining:
                if freed_extra <= 0:
                    break
                pay = min(target["balance"], freed_extra)
                target["balance"] -= pay
                freed_extra -= pay
                if target["balance"] <= 0.01 and target["name"] not in payoff_order:
                    target["balance"] = 0.0
                    payoff_order.append(target["name"])

    return {
        "strategy": strategy,
        "months_to_debt_free": months,
        "total_interest_paid": round(total_interest, 2),
        "payoff_order": payoff_order,
    }


def _build_wealth_summary(user_id: int, db: Session, extra_payment: float) -> WealthSummaryResponse:
    items = db.query(AccountItem).filter(AccountItem.user_id == user_id).order_by(AccountItem.kind.asc(), AccountItem.balance.desc()).all()

    assets = [i for i in items if i.kind == "asset"]
    debts = [i for i in items if i.kind == "debt"]

    total_assets = round(sum(a.balance for a in assets), 2)
    total_debt = round(sum(d.balance for d in debts), 2)
    net_worth = round(total_assets - total_debt, 2)
    ratio = round((total_debt / total_assets * 100.0) if total_assets > 0 else (100.0 if total_debt > 0 else 0.0), 1)

    min_sim = _simulate_payoff(debts, "minimum", 0.0)
    aval_sim = _simulate_payoff(debts, "avalanche", extra_payment)
    snow_sim = _simulate_payoff(debts, "snowball", extra_payment)

    base_int = min_sim["total_interest_paid"]

    min_res = PayoffStrategyResult(
        strategy="minimum",
        months_to_debt_free=min_sim["months_to_debt_free"],
        total_interest_paid=min_sim["total_interest_paid"],
        interest_saved_vs_minimum=0.0,
        payoff_order=min_sim["payoff_order"],
    )
    aval_res = PayoffStrategyResult(
        strategy="avalanche",
        months_to_debt_free=aval_sim["months_to_debt_free"],
        total_interest_paid=aval_sim["total_interest_paid"],
        interest_saved_vs_minimum=round(max(0.0, base_int - aval_sim["total_interest_paid"]), 2),
        payoff_order=aval_sim["payoff_order"],
    )
    snow_res = PayoffStrategyResult(
        strategy="snowball",
        months_to_debt_free=snow_sim["months_to_debt_free"],
        total_interest_paid=snow_sim["total_interest_paid"],
        interest_saved_vs_minimum=round(max(0.0, base_int - snow_sim["total_interest_paid"]), 2),
        payoff_order=snow_sim["payoff_order"],
    )

    if not debts:
        rec = "Debt-Free (Focus on Growing Assets)"
    elif aval_res.total_interest_paid <= snow_res.total_interest_paid:
        rec = "Avalanche (Saves Highest Interest)"
    else:
        rec = "Snowball (Fastest Quick Wins)"

    return WealthSummaryResponse(
        total_assets=total_assets,
        total_debt=total_debt,
        net_worth=net_worth,
        debt_to_asset_ratio_pct=ratio,
        extra_monthly_payment=round(extra_payment, 2),
        items=items,
        minimum_only=min_res,
        avalanche=aval_res,
        snowball=snow_res,
        recommended_strategy=rec,
    )


@router.get("/summary", response_model=WealthSummaryResponse)
def get_wealth_summary(
    extra_payment: float = Query(200.0, ge=0.0, le=50000.0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns Net Worth, asset/debt items, and Avalanche vs Snowball debt payoff projections."""
    return _build_wealth_summary(user_id=current_user.id, db=db, extra_payment=extra_payment)


@router.post("/items", response_model=AccountItemResponse, status_code=status.HTTP_201_CREATED)
def create_wealth_item(
    payload: AccountItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = AccountItem(
        user_id=current_user.id,
        name=payload.name.strip(),
        kind=payload.kind,
        category=payload.category.strip(),
        balance=round(payload.balance, 2),
        apr=round(payload.apr if payload.kind == "debt" else 0.0, 2),
        min_payment=round(payload.min_payment if payload.kind == "debt" else 0.0, 2),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/items/{item_id}", response_model=AccountItemResponse)
def update_wealth_item(
    item_id: int,
    payload: AccountItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(AccountItem).filter(AccountItem.id == item_id, AccountItem.user_id == current_user.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account item not found.")

    if payload.name is not None:
        item.name = payload.name.strip()
    if payload.category is not None:
        item.category = payload.category.strip()
    if payload.balance is not None:
        item.balance = round(payload.balance, 2)
    if payload.apr is not None and item.kind == "debt":
        item.apr = round(payload.apr, 2)
    if payload.min_payment is not None and item.kind == "debt":
        item.min_payment = round(payload.min_payment, 2)

    db.commit()
    db.refresh(item)
    return item


@router.delete("/items/{item_id}")
def delete_wealth_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(AccountItem).filter(AccountItem.id == item_id, AccountItem.user_id == current_user.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account item not found.")
    db.delete(item)
    db.commit()
    return {"message": "Item deleted.", "id": item_id}
