from typing import List, Optional
from collections import defaultdict
from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy.orm import Session

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.transaction import Transaction
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.analytics import (
    DashboardSummary,
    CategoryBreakdownItem,
    MonthlyCashFlowItem,
    DailySpendingItem
)
from finance_app.services.analytics_engine import (
    get_dashboard_summary,
    get_category_breakdown,
    get_monthly_cashflow,
    get_daily_trend,
    detect_subscriptions,
    generate_financial_excel_report,
    generate_financial_pdf_report,
    generate_html_report
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])

@router.get("/summary", response_model=DashboardSummary)
def fetch_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Calculates all headline financial KPIs, savings rates, and MoM deltas."""
    return get_dashboard_summary(user=current_user, db=db)

@router.get("/categories", response_model=List[CategoryBreakdownItem])
def fetch_category_breakdown(
    month_year: Optional[str] = Query(None, description="Optional 'YYYY-MM' filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Returns category-level expenditure breakdown with percentage distributions."""
    return get_category_breakdown(user_id=current_user.id, db=db, month_year=month_year)

@router.get("/monthly-cashflow", response_model=List[MonthlyCashFlowItem])
def fetch_monthly_cashflow(
    months: int = Query(12, ge=1, le=60),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Returns historical monthly income vs. expense cash flows."""
    return get_monthly_cashflow(user_id=current_user.id, db=db, months_limit=months)

@router.get("/daily-trend", response_model=List[DailySpendingItem])
def fetch_daily_trend(
    days: int = Query(30, ge=7, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Returns day-by-day expense totals over the specified window."""
    return get_daily_trend(user_id=current_user.id, db=db, days=days)

@router.get("/subscriptions")
def fetch_subscriptions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Identifies recurring subscriptions, annual commitments, and money leaks."""
    return detect_subscriptions(user_id=current_user.id, db=db)

@router.get("/export/excel")
def export_excel(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Streams a formatted, multi-tab Excel financial workbook."""
    excel_stream = generate_financial_excel_report(user=current_user, db=db)
    filename = f"financial_report_{current_user.full_name.replace(' ', '_').lower()}.xlsx"

    return StreamingResponse(
        excel_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/export/pdf")
def export_pdf(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Streams a formatted, executive PDF financial statement."""
    pdf_stream = generate_financial_pdf_report(user=current_user, db=db)
    filename = f"financial_statement_{current_user.full_name.replace(' ', '_').lower()}.pdf"

    return StreamingResponse(
        pdf_stream,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/report/html", response_class=HTMLResponse)
def print_report_html(
    autoprint: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Renders a printable executive financial report with optional auto-print."""
    return generate_html_report(user=current_user, db=db, autoprint=autoprint)


def _compute_tax_summary(user: User, db: Session) -> dict:
    txs = db.query(Transaction).filter(
        Transaction.user_id == user.id,
        Transaction.is_tax_deductible == True,
    ).order_by(Transaction.date.desc()).all()

    by_category: dict[str, float] = defaultdict(float)
    total_deductible = 0.0
    items = []
    for t in txs:
        cat_name = t.category.name if t.category else "Uncategorized"
        by_category[cat_name] += t.amount
        total_deductible += t.amount
        items.append({
            "id": t.id,
            "date": t.date.isoformat(),
            "description": t.description,
            "category": cat_name,
            "amount": round(t.amount, 2),
        })

    estimated_tax_shield = round(total_deductible * 0.22, 2)
    return {
        "currency": user.currency,
        "deductible_count": len(txs),
        "total_deductible": round(total_deductible, 2),
        "estimated_tax_shield_22pct": estimated_tax_shield,
        "by_category": [
            {"category": k, "total": round(v, 2)}
            for k, v in sorted(by_category.items(), key=lambda x: -x[1])
        ],
        "items": items,
    }


@router.get("/tax-summary")
def fetch_tax_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Summarizes transactions tagged as tax-deductible with estimated tax shield."""
    return _compute_tax_summary(user=current_user, db=db)


@router.get("/export/tax-report", response_class=HTMLResponse)
def export_tax_report_html(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generates a printable CPA-ready Tax Deduction Dossier."""
    data = _compute_tax_summary(user=current_user, db=db)
    curr = data["currency"]
    rows_html = "".join(
        f"<tr><td>{i['date']}</td><td>{i['description']}</td><td>{i['category']}</td><td style='text-align:right;'>{curr} {i['amount']:,.2f}</td></tr>"
        for i in data["items"]
    ) or "<tr><td colspan='4' style='text-align:center;color:#64748B;'>No transactions tagged as Tax Deductible yet.</td></tr>"

    cat_rows = "".join(
        f"<li><strong>{c['category']}</strong>: {curr} {c['total']:,.2f}</li>"
        for c in data["by_category"]
    ) or "<li>No deductible categories recorded.</li>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><title>Tax Deduction Dossier - {current_user.full_name}</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color: #0F172A; margin: 40px; max-width: 900px; }}
h1 {{ margin-bottom: 4px; }} .sub {{ color: #64748B; margin-bottom: 24px; }}
.kpi {{ display: flex; gap: 16px; margin-bottom: 24px; }}
.card {{ flex: 1; border: 1px solid #E2E8F0; border-radius: 10px; padding: 16px; background: #F8FAFC; }}
.val {{ font-size: 1.5rem; font-weight: 800; color: #4F46E5; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
th, td {{ border-bottom: 1px solid #E2E8F0; padding: 10px 8px; text-align: left; font-size: 0.9rem; }}
th {{ background: #F1F5F9; }}
@media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
<div class="no-print" style="margin-bottom:16px;"><button onclick="window.print()" style="padding:8px 16px;background:#4F46E5;color:#fff;border:none;border-radius:6px;cursor:pointer;">Print / Save as PDF</button></div>
<h1>🧾 Tax Deduction & Write-Off Dossier</h1>
<p class="sub">Prepared for {current_user.full_name} ({current_user.email}) • Reporting Currency: {curr}</p>
<div class="kpi">
  <div class="card"><div>Deductible Items</div><div class="val">{data['deductible_count']}</div></div>
  <div class="card"><div>Total Write-Offs</div><div class="val">{curr} {data['total_deductible']:,.2f}</div></div>
  <div class="card"><div>Est. Tax Shield (22%)</div><div class="val">{curr} {data['estimated_tax_shield_22pct']:,.2f}</div></div>
</div>
<h3>Breakdown by Category</h3>
<ul>{cat_rows}</ul>
<h3>Itemized Ledger</h3>
<table><thead><tr><th>Date</th><th>Description</th><th>Category</th><th style='text-align:right;'>Amount</th></tr></thead><tbody>{rows_html}</tbody></table>
</body></html>"""
