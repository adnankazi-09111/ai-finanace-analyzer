import io
import math
from datetime import date, datetime, timedelta
from typing import List, Optional, Dict, Any
from collections import defaultdict
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
import xlsxwriter

from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.schemas.analytics import (
    DashboardSummary,
    CategoryBreakdownItem,
    MonthlyCashFlowItem,
    DailySpendingItem
)

import statistics

KNOWN_SUBSCRIPTIONS = [
    "netflix", "spotify", "hulu", "disney", "amazon prime", "apple music",
    "apple one", "apple tv", "icloud", "google one", "google workspace",
    "chatgpt", "openai", "gym", "fitness", "equinox", "patreon", "medium",
    "substack", "aws", "adobe", "github", "dropbox", "youtube", "playstation"
]

EXCLUDED_AUTO_SUB_CATEGORIES = {
    "housing & rent", "rent & housing", "groceries", "food & dining",
    "transportation", "shopping & gadgets", "travel",
}

def _prev_month(year: int, month: int) -> tuple[int, int]:
    """Returns the (year, month) of the preceding month."""
    if month == 1:
        return year - 1, 12
    return year, month - 1

def get_dashboard_summary(user: User, db: Session) -> DashboardSummary:
    """Calculates all primary KPIs and Month-over-Month metrics for the user."""
    transactions = db.query(Transaction).filter(Transaction.user_id == user.id).all()

    total_income = 0.0
    total_expenses = 0.0
    tx_count = len(transactions)

    today = date.today()
    if transactions:
        latest_tx_date = max(t.date for t in transactions)
        ref_year, ref_month = latest_tx_date.year, latest_tx_date.month
    else:
        ref_year, ref_month = today.year, today.month

    prev_year, prev_month = _prev_month(ref_year, ref_month)

    curr_month_income = 0.0
    curr_month_expense = 0.0
    prev_month_income = 0.0
    prev_month_expense = 0.0

    for t in transactions:
        if t.type == "income":
            total_income += t.amount
            if t.date.year == ref_year and t.date.month == ref_month:
                curr_month_income += t.amount
            elif t.date.year == prev_year and t.date.month == prev_month:
                prev_month_income += t.amount
        elif t.type == "expense":
            total_expenses += t.amount
            if t.date.year == ref_year and t.date.month == ref_month:
                curr_month_expense += t.amount
            elif t.date.year == prev_year and t.date.month == prev_month:
                prev_month_expense += t.amount

    net_savings = total_income - total_expenses
    savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0.0
    curr_savings = curr_month_income - curr_month_expense

    mom_income_pct = None
    if prev_month_income > 0:
        mom_income_pct = round(((curr_month_income - prev_month_income) / prev_month_income) * 100, 2)

    mom_expense_pct = None
    if prev_month_expense > 0:
        mom_expense_pct = round(((curr_month_expense - prev_month_expense) / prev_month_expense) * 100, 2)

    return DashboardSummary(
        total_income=round(total_income, 2),
        total_expenses=round(total_expenses, 2),
        net_savings=round(net_savings, 2),
        savings_rate_percentage=round(savings_rate, 2),
        current_month_income=round(curr_month_income, 2),
        current_month_expenses=round(curr_month_expense, 2),
        current_month_savings=round(curr_savings, 2),
        mom_income_change_pct=mom_income_pct,
        mom_expense_change_pct=mom_expense_pct,
        transaction_count=tx_count,
        currency=user.currency
    )

def get_category_breakdown(
    user_id: int,
    db: Session,
    month_year: Optional[str] = None
) -> List[CategoryBreakdownItem]:
    """Aggregates expenses by category, calculating sums and percentages."""
    query = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense"
    )

    if month_year:
        try:
            y, m = map(int, month_year.split("-"))
            query = query.filter(
                func.strftime("%Y-%m", Transaction.date) == f"{y:04d}-{m:02d}"
            )
        except Exception:
            pass

    expenses = query.all()
    total_spent = sum(e.amount for e in expenses)

    category_map: Dict[Optional[int], Dict[str, Any]] = defaultdict(lambda: {
        "amount": 0.0,
        "count": 0,
        "name": "Uncategorized",
        "color": "#6B7280",
        "icon": "tag"
    })

    for e in expenses:
        cat_id = e.category_id
        entry = category_map[cat_id]
        entry["amount"] += e.amount
        entry["count"] += 1
        if e.category:
            entry["name"] = e.category.name
            entry["color"] = e.category.color
            entry["icon"] = e.category.icon

    items: List[CategoryBreakdownItem] = []
    for cat_id, data in category_map.items():
        pct = (data["amount"] / total_spent * 100) if total_spent > 0 else 0.0
        items.append(
            CategoryBreakdownItem(
                category_id=cat_id,
                category_name=data["name"],
                category_color=data["color"],
                category_icon=data["icon"],
                total_amount=round(data["amount"], 2),
                percentage_of_total=round(pct, 2),
                transaction_count=data["count"]
            )
        )

    items.sort(key=lambda x: x.total_amount, reverse=True)
    return items

def get_monthly_cashflow(
    user_id: int,
    db: Session,
    months_limit: int = 12
) -> List[MonthlyCashFlowItem]:
    """Computes chronological monthly cash flow (income, expense, net savings)."""
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id
    ).order_by(Transaction.date.asc()).all()

    if not transactions:
        return []

    month_buckets: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"income": 0.0, "expense": 0.0}
    )

    for t in transactions:
        bucket_key = t.date.strftime("%Y-%m")
        if t.type == "income":
            month_buckets[bucket_key]["income"] += t.amount
        elif t.type == "expense":
            month_buckets[bucket_key]["expense"] += t.amount

    sorted_keys = sorted(month_buckets.keys())
    if len(sorted_keys) > months_limit:
        sorted_keys = sorted_keys[-months_limit:]

    results: List[MonthlyCashFlowItem] = []
    for k in sorted_keys:
        dt = datetime.strptime(k, "%Y-%m")
        label = dt.strftime("%b %Y")
        inc = round(month_buckets[k]["income"], 2)
        exp = round(month_buckets[k]["expense"], 2)
        net = round(inc - exp, 2)
        results.append(
            MonthlyCashFlowItem(
                month_year=k,
                month_label=label,
                total_income=inc,
                total_expense=exp,
                net_savings=net
            )
        )

    return results

def get_daily_trend(
    user_id: int,
    db: Session,
    days: int = 30
) -> List[DailySpendingItem]:
    """Returns daily expense sums over the last N days."""
    today = date.today()
    start_date = today - timedelta(days=days)

    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
        Transaction.date >= start_date
    ).all()

    daily_totals: Dict[str, float] = defaultdict(float)
    for i in range(days + 1):
        d_str = (start_date + timedelta(days=i)).strftime("%Y-%m-%d")
        daily_totals[d_str] = 0.0

    for t in transactions:
        d_str = t.date.strftime("%Y-%m-%d")
        daily_totals[d_str] += t.amount

    return [
        DailySpendingItem(date=d, amount=round(amt, 2))
        for d, amt in sorted(daily_totals.items())
    ]

# =====================================================================
# NEW: Subscription & "Silent Money Leak" Hunter
# =====================================================================
def evaluate_recurring_subscription(txs: List[Transaction]) -> Optional[dict]:
    """
    Verifies whether a merchant group represents a genuine recurring subscription/bill:
    requires repeated charges at regular intervals with similar amounts (allowing
    price increases up to +75% / +$15), or an explicit user `is_recurring` flag.
    """
    if not txs:
        return None

    ordered = sorted(txs, key=lambda x: x.date, reverse=True)
    latest = ordered[0]
    amt = round(float(latest.amount), 2)
    cat_name = (latest.category.name if latest.category else "Subscriptions").strip()
    cat_low = cat_name.lower()
    desc_low = latest.description.strip().lower()

    has_flag = any(bool(t.is_recurring) for t in ordered)
    is_known = any(kw in desc_low for kw in KNOWN_SUBSCRIPTIONS)

    # Check price similarity across history while permitting price hikes
    amounts = [float(t.amount) for t in ordered if t.amount is not None and t.amount > 0]
    if not amounts:
        return None
    min_amt, max_amt = min(amounts), max(amounts)
    med_amt = float(statistics.median(amounts))
    amounts_similar = (max_amt / max(min_amt, 1e-6)) <= 1.75 or (max_amt - min_amt) <= 15.0

    # Determine interval regularity across unique billing dates
    unique_dates = sorted({t.date for t in ordered}, reverse=True)
    gaps = [(unique_dates[i] - unique_dates[i + 1]).days for i in range(len(unique_dates) - 1)]

    cadence_label = "Monthly"
    cycle_days = 30
    regular_interval = False
    if gaps:
        cadence_rules = [
            (6, 8, "Weekly", 7),
            (12, 16, "Biweekly", 14),
            (18, 45, "Monthly", 30),
            (80, 100, "Quarterly", 90),
            (340, 385, "Annual", 365),
        ]
        for lo, hi, lbl, step in cadence_rules:
            matched = [g for g in gaps if lo <= g <= hi]
            if len(matched) >= max(1, (len(gaps) + 1) // 2):
                spread_ok = len(matched) == 1 or (max(matched) - min(matched)) <= max(12, int(step * 0.35))
                if spread_ok:
                    regular_interval = True
                    cadence_label = lbl
                    cycle_days = step
                    break

    if not has_flag:
        # Strict automated verification: repeated charges + regular intervals + similar amounts
        if len(ordered) < 2 or not regular_interval or not amounts_similar:
            return None
        if cat_low in EXCLUDED_AUTO_SUB_CATEGORIES and not is_known:
            return None
        if amt > 500.0 and not is_known:
            return None

    return {
        "merchant": latest.description,
        "category": cat_name,
        "amount": amt,
        "median_amount": round(med_amt, 2),
        "billing_cycle": cadence_label,
        "cycle_days": cycle_days,
        "latest_charge_date": latest.date,
        "next_expected_date": latest.date + timedelta(days=cycle_days),
        "charge_count": len(ordered),
        "is_known": is_known,
        "has_flag": has_flag,
        "ordered_txs": ordered,
    }


def detect_subscriptions(user_id: int, db: Session) -> dict:
    """
    Identifies recurring subscriptions and periodic bills, calculating
    monthly commitments, annual burn, and potential leak savings.
    """
    transactions = db.query(Transaction).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense"
    ).order_by(Transaction.date.desc()).all()

    merchant_groups: Dict[str, List[Transaction]] = defaultdict(list)
    for t in transactions:
        words = t.description.strip().lower().split()
        m_key = " ".join(words[:2]) if len(words) >= 2 else t.description.strip().lower()
        merchant_groups[m_key].append(t)

    subscriptions = []
    seen_keys = set()
    total_monthly = 0.0

    for m_key, txs in merchant_groups.items():
        if m_key in seen_keys:
            continue
        evaluated = evaluate_recurring_subscription(txs)
        if not evaluated:
            continue
        seen_keys.add(m_key)

        amt = evaluated["amount"]
        monthly_equiv = amt if evaluated["cycle_days"] <= 35 else round(amt * (30.0 / evaluated["cycle_days"]), 2)
        if evaluated["cycle_days"] <= 14:
            monthly_equiv = round(amt * (30.0 / evaluated["cycle_days"]), 2)
        annual_cost = round(monthly_equiv * 12.0, 2)
        total_monthly += monthly_equiv

        display_name = evaluated["merchant"]
        suggestion = "Active & Regular"
        if evaluated["is_known"] and amt >= 15.0:
            suggestion = "Consider annual plan discount or pausing if unused"
        elif any(kw in display_name.lower() for kw in ["cloud", "storage", "patreon", "medium"]):
            suggestion = "Audit usage frequency"

        subscriptions.append({
            "merchant": display_name,
            "category": evaluated["category"],
            "amount": amt,
            "billing_cycle": evaluated["billing_cycle"],
            "annual_cost": annual_cost,
            "latest_charge_date": evaluated["latest_charge_date"].strftime("%Y-%m-%d"),
            "next_expected_date": evaluated["next_expected_date"].strftime("%b %d, %Y"),
            "suggestion": suggestion,
        })

    subscriptions.sort(key=lambda x: x["amount"], reverse=True)
    potential_savings = round(
        sum(s["annual_cost"] for s in subscriptions if "Audit" in s["suggestion"] or "Consider" in s["suggestion"]),
        2,
    )

    return {
        "subscriptions": subscriptions,
        "active_subscription_count": len(subscriptions),
        "total_monthly_commitment": round(total_monthly, 2),
        "total_annual_commitment": round(total_monthly * 12.0, 2),
        "potential_annual_savings": potential_savings,
    }

# =====================================================================
# NEW: Executive Excel Financial Workbook Generator
# =====================================================================
def generate_financial_excel_report(user: User, db: Session) -> io.BytesIO:
    """
    Builds a professional multi-sheet Excel workbook with executive styling.
    """
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})

    # Styles
    header_fmt = workbook.add_format({
        'bold': True, 'bg_color': '#4F46E5', 'font_color': '#FFFFFF',
        'border': 1, 'align': 'center', 'valign': 'vcenter'
    })
    title_fmt = workbook.add_format({
        'bold': True, 'font_size': 16, 'font_color': '#111827'
    })
    bold_fmt = workbook.add_format({'bold': True})
    currency_fmt = workbook.add_format({'num_format': '$#,##0.00'})
    percent_fmt = workbook.add_format({'num_format': '0.0%'})
    date_fmt = workbook.add_format({'num_format': 'yyyy-mm-dd', 'align': 'center'})

    # 1. Sheet: Executive Summary
    ws_sum = workbook.add_worksheet('Executive Summary')
    ws_sum.write('A1', f'{user.full_name} - Financial Intelligence Report', title_fmt)
    ws_sum.write('A2', f'Generated on: {date.today().strftime("%B %d, %Y")} | Currency: {user.currency}')

    summary = get_dashboard_summary(user=user, db=db)
    metrics = [
        ("Total Income", summary.total_income),
        ("Total Expenses", summary.total_expenses),
        ("Cumulative Net Savings", summary.net_savings),
        ("Savings Rate", summary.savings_rate_percentage / 100.0),
        ("Active Month Income", summary.current_month_income),
        ("Active Month Expenses", summary.current_month_expenses),
        ("Active Month Net Savings", summary.current_month_savings),
        ("Total Transactions Logged", summary.transaction_count)
    ]

    ws_sum.write('A4', 'Key Financial Performance Indicator', header_fmt)
    ws_sum.write('B4', 'Value', header_fmt)
    ws_sum.set_column('A:A', 35)
    ws_sum.set_column('B:B', 20)

    for row_idx, (kpi, val) in enumerate(metrics, start=4):
        ws_sum.write(row_idx, 0, kpi, bold_fmt)
        if "Rate" in kpi:
            ws_sum.write(row_idx, 1, val, percent_fmt)
        elif "Transactions" in kpi:
            ws_sum.write(row_idx, 1, val)
        else:
            ws_sum.write(row_idx, 1, val, currency_fmt)

    # 2. Sheet: Transactions Ledger
    ws_tx = workbook.add_worksheet('Transactions')
    tx_headers = ['ID', 'Date', 'Description', 'Category', 'Type', 'Amount', 'Payment Method']
    for col_idx, h in enumerate(tx_headers):
        ws_tx.write(0, col_idx, h, header_fmt)
    ws_tx.set_column('A:A', 8)
    ws_tx.set_column('B:B', 14)
    ws_tx.set_column('C:C', 35)
    ws_tx.set_column('D:D', 22)
    ws_tx.set_column('E:E', 12)
    ws_tx.set_column('F:F', 16)
    ws_tx.set_column('G:G', 18)

    transactions = db.query(Transaction).filter(Transaction.user_id == user.id).order_by(Transaction.date.desc()).all()
    for row_idx, t in enumerate(transactions, start=1):
        ws_tx.write(row_idx, 0, t.id)
        ws_tx.write(row_idx, 1, t.date.strftime("%Y-%m-%d"), date_fmt)
        ws_tx.write(row_idx, 2, t.description)
        ws_tx.write(row_idx, 3, t.category.name if t.category else "Uncategorized")
        ws_tx.write(row_idx, 4, t.type.capitalize())
        ws_tx.write(row_idx, 5, t.amount, currency_fmt)
        ws_tx.write(row_idx, 6, t.payment_method)

    # 3. Sheet: Category Breakdown
    ws_cat = workbook.add_worksheet('Categories')
    ws_cat.write(0, 0, 'Category Name', header_fmt)
    ws_cat.write(0, 1, 'Total Spend', header_fmt)
    ws_cat.write(0, 2, 'Share of Total Outflow', header_fmt)
    ws_cat.write(0, 3, 'Transaction Count', header_fmt)
    ws_cat.set_column('A:A', 25)
    ws_cat.set_column('B:B', 16)
    ws_cat.set_column('C:C', 22)
    ws_cat.set_column('D:D', 18)

    cats = get_category_breakdown(user_id=user.id, db=db)
    for row_idx, c in enumerate(cats, start=1):
        ws_cat.write(row_idx, 0, c.category_name, bold_fmt)
        ws_cat.write(row_idx, 1, c.total_amount, currency_fmt)
        ws_cat.write(row_idx, 2, c.percentage_of_total / 100.0, percent_fmt)
        ws_cat.write(row_idx, 3, c.transaction_count)

    workbook.close()
    output.seek(0)
    return output

# =====================================================================
# Pure-Python Standalone PDF Financial Statement Generator
# =====================================================================
class FinancialPDFGenerator:
    """
    Lightweight, standards-compliant PDF 1.4 vector generator.
    Creates publication-ready financial statements with zero external dependencies.
    """
    def __init__(self):
        self.pages: List[str] = []
        self.current_stream: List[str] = []

    def new_page(self):
        if self.current_stream:
            self.pages.append("\n".join(self.current_stream))
            self.current_stream = []

    def add_text(self, text: str, x: float, y: float, size: float = 10, font: str = 'F1', rgb: tuple = (0.1, 0.1, 0.1)):
        clean = str(text).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        self.current_stream.append(f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg")
        self.current_stream.append(f"BT /{font} {size} Tf {x:.2f} {y:.2f} Td ({clean}) Tj ET")

    def add_rect(self, x: float, y: float, w: float, h: float, fill_rgb: tuple = None, stroke_rgb: tuple = None, line_width: float = 1):
        cmd = []
        if line_width != 1:
            cmd.append(f"{line_width:.2f} w")
        if fill_rgb:
            cmd.append(f"{fill_rgb[0]:.2f} {fill_rgb[1]:.2f} {fill_rgb[2]:.2f} rg")
        if stroke_rgb:
            cmd.append(f"{stroke_rgb[0]:.2f} {stroke_rgb[1]:.2f} {stroke_rgb[2]:.2f} RG")
        cmd.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re")
        if fill_rgb and stroke_rgb:
            cmd.append("B")
        elif fill_rgb:
            cmd.append("f")
        else:
            cmd.append("S")
        self.current_stream.append(" ".join(cmd))

    def add_line(self, x1: float, y1: float, x2: float, y2: float, stroke_rgb: tuple = (0.8, 0.8, 0.8), width: float = 1):
        self.current_stream.append(f"{stroke_rgb[0]:.2f} {stroke_rgb[1]:.2f} {stroke_rgb[2]:.2f} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def render(self) -> io.BytesIO:
        if self.current_stream:
            self.pages.append("\n".join(self.current_stream))

        out = io.BytesIO()
        out.write(b"%PDF-1.4\n")
        page_count = len(self.pages)
        page_obj_ids = [5 + 2 * i for i in range(page_count)]
        kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
        objs = {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            2: f"<< /Type /Pages /Kids [{kids_str}] /Count {page_count} >>".encode('latin-1'),
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"
        }
        for idx, page_content in enumerate(self.pages):
            pid = page_obj_ids[idx]
            cid = pid + 1
            content_bytes = page_content.encode('latin-1', 'replace')
            objs[pid] = f"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /MediaBox [0 0 595 842] /Contents {cid} 0 R >>".encode('latin-1')
            objs[cid] = f"<< /Length {len(content_bytes)} >>\nstream\n".encode('latin-1') + content_bytes + b"\nendstream"

        offsets = {}
        for oid in sorted(objs.keys()):
            offsets[oid] = out.tell()
            out.write(f"{oid} 0 obj\n".encode('latin-1'))
            out.write(objs[oid])
            out.write(b"\nendobj\n")

        xref_pos = out.tell()
        total_objs = max(objs.keys()) + 1
        out.write(f"xref\n0 {total_objs}\n0000000000 65535 f \n".encode('latin-1'))
        for oid in range(1, total_objs):
            off = offsets.get(oid, 0)
            out.write(f"{off:010d} 00000 n \n".encode('latin-1'))
        out.write(f"trailer\n<< /Size {total_objs} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode('latin-1'))
        out.seek(0)
        return out


def generate_financial_pdf_report(user: User, db: Session) -> io.BytesIO:
    """
    Generates an executive, publication-grade individual Income & Expense PDF Statement.
    """
    summary = get_dashboard_summary(user=user, db=db)
    cats = get_category_breakdown(user_id=user.id, db=db)
    subs = detect_subscriptions(user_id=user.id, db=db)
    recent_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.date.desc())
        .limit(25)
        .all()
    )
    curr = user.currency

    pdf = FinancialPDFGenerator()

    # ==========================================
    # PAGE 1: Executive Income & Expense Summary
    # ==========================================
    # Top Banner
    pdf.add_rect(35, 785, 525, 42, fill_rgb=(0.22, 0.20, 0.72))
    pdf.add_text("AI-POWERED PERSONAL FINANCE ANALYZER", 48, 808, size=13, font="F2", rgb=(1, 1, 1))
    pdf.add_text("OFFICIAL INDIVIDUAL INCOME & EXPENSE STATEMENT", 48, 794, size=9, font="F1", rgb=(0.85, 0.88, 1))

    # Account Profile Details Block
    pdf.add_rect(35, 715, 525, 58, fill_rgb=(0.97, 0.98, 1.0), stroke_rgb=(0.85, 0.88, 0.95), line_width=1)
    pdf.add_text(f"Account Holder: {user.full_name}", 48, 755, size=11, font="F2", rgb=(0.1, 0.15, 0.3))
    pdf.add_text(f"Registered Email: {user.email}", 48, 740, size=9, font="F1", rgb=(0.35, 0.4, 0.5))
    pdf.add_text(f"Report Issue Date: {date.today().strftime('%B %d, %Y')}", 320, 755, size=9, font="F1", rgb=(0.35, 0.4, 0.5))
    pdf.add_text(f"Base Currency: {curr} (Standard ISO)", 320, 740, size=9, font="F1", rgb=(0.35, 0.4, 0.5))
    pdf.add_text("Status: Verified & Certified Individual Account", 48, 725, size=8, font="F2", rgb=(0.1, 0.6, 0.3))

    # 4 Executive KPI Cards
    # Box 1: Total Income
    pdf.add_rect(35, 645, 125, 55, fill_rgb=(0.95, 0.99, 0.96), stroke_rgb=(0.75, 0.90, 0.80))
    pdf.add_text("TOTAL INCOME", 43, 684, size=8, font="F2", rgb=(0.2, 0.5, 0.3))
    pdf.add_text(f"{curr} {summary.total_income:,.2f}", 43, 663, size=12, font="F2", rgb=(0.08, 0.45, 0.22))
    pdf.add_text("Verified Inflows", 43, 652, size=7, font="F1", rgb=(0.4, 0.6, 0.45))

    # Box 2: Total Expenses
    pdf.add_rect(168, 645, 125, 55, fill_rgb=(1.0, 0.96, 0.96), stroke_rgb=(0.95, 0.80, 0.80))
    pdf.add_text("TOTAL EXPENSES", 176, 684, size=8, font="F2", rgb=(0.7, 0.2, 0.2))
    pdf.add_text(f"{curr} {summary.total_expenses:,.2f}", 176, 663, size=12, font="F2", rgb=(0.75, 0.15, 0.15))
    pdf.add_text("Verified Outflows", 176, 652, size=7, font="F1", rgb=(0.6, 0.4, 0.4))

    # Box 3: Net Savings
    pdf.add_rect(301, 645, 125, 55, fill_rgb=(0.95, 0.97, 1.0), stroke_rgb=(0.80, 0.85, 0.95))
    pdf.add_text("NET SAVINGS", 309, 684, size=8, font="F2", rgb=(0.2, 0.3, 0.7))
    pdf.add_text(f"{curr} {summary.net_savings:,.2f}", 309, 663, size=12, font="F2", rgb=(0.15, 0.25, 0.75))
    pdf.add_text("Net Capital Retained", 309, 652, size=7, font="F1", rgb=(0.4, 0.45, 0.6))

    # Box 4: Savings Rate
    pdf.add_rect(434, 645, 126, 55, fill_rgb=(0.98, 0.96, 1.0), stroke_rgb=(0.88, 0.80, 0.95))
    pdf.add_text("SAVINGS RATE", 442, 684, size=8, font="F2", rgb=(0.5, 0.2, 0.7))
    pdf.add_text(f"{summary.savings_rate_percentage:.1f}%", 442, 663, size=12, font="F2", rgb=(0.45, 0.15, 0.75))
    bench = "Target Exceeded" if summary.savings_rate_percentage >= 20 else "Target 20.0%"
    pdf.add_text(bench, 442, 652, size=7, font="F1", rgb=(0.5, 0.4, 0.6))

    # Section 1: Category Expenditure Distribution
    pdf.add_text("CATEGORY EXPENDITURE BREAKDOWN", 35, 622, size=10, font="F2", rgb=(0.15, 0.2, 0.35))
    pdf.add_rect(35, 604, 525, 16, fill_rgb=(0.25, 0.23, 0.85))
    pdf.add_text("Category Name", 43, 608, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Total Spend", 250, 608, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Share of Outflow", 370, 608, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Transactions", 480, 608, size=8, font="F2", rgb=(1, 1, 1))

    y_pos = 588
    for i, c in enumerate(cats[:9]):
        row_bg = (0.97, 0.98, 1.0) if i % 2 == 0 else (1.0, 1.0, 1.0)
        pdf.add_rect(35, y_pos - 3, 525, 16, fill_rgb=row_bg)
        pdf.add_text(c.category_name, 43, y_pos + 1, size=8, font="F1", rgb=(0.15, 0.15, 0.2))
        pdf.add_text(f"{curr} {c.total_amount:,.2f}", 250, y_pos + 1, size=8, font="F2", rgb=(0.1, 0.1, 0.1))
        pdf.add_text(f"{c.percentage_of_total:.1f}%", 370, y_pos + 1, size=8, font="F1", rgb=(0.3, 0.3, 0.4))
        pdf.add_text(str(c.transaction_count), 480, y_pos + 1, size=8, font="F1", rgb=(0.3, 0.3, 0.4))
        y_pos -= 16

    # Section 2: Subscriptions & Recurring Outflows
    y_pos -= 8
    pdf.add_text(f"RECURRING SUBSCRIPTIONS & MONEY LEAKS ({curr} {subs['total_annual_commitment']:,.2f}/yr)", 35, y_pos, size=10, font="F2", rgb=(0.15, 0.2, 0.35))
    y_pos -= 18
    pdf.add_rect(35, y_pos, 525, 16, fill_rgb=(0.25, 0.23, 0.85))
    pdf.add_text("Service / Merchant", 43, y_pos + 4, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Category", 180, y_pos + 4, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Monthly Cost", 280, y_pos + 4, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Annual Outflow", 370, y_pos + 4, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Optimization Action", 460, y_pos + 4, size=8, font="F2", rgb=(1, 1, 1))

    y_pos -= 16
    for i, s in enumerate(subs["subscriptions"][:6]):
        row_bg = (0.97, 0.98, 1.0) if i % 2 == 0 else (1.0, 1.0, 1.0)
        pdf.add_rect(35, y_pos - 3, 525, 16, fill_rgb=row_bg)
        pdf.add_text(s["merchant"][:20], 43, y_pos + 1, size=8, font="F2", rgb=(0.15, 0.15, 0.2))
        pdf.add_text(s["category"][:16], 180, y_pos + 1, size=8, font="F1", rgb=(0.3, 0.3, 0.4))
        pdf.add_text(f"{curr} {s['amount']:,.2f}", 280, y_pos + 1, size=8, font="F1", rgb=(0.1, 0.1, 0.1))
        pdf.add_text(f"{curr} {s['annual_cost']:,.2f}", 370, y_pos + 1, size=8, font="F2", rgb=(0.7, 0.2, 0.2))
        pdf.add_text(s["suggestion"][:20], 460, y_pos + 1, size=8, font="F1", rgb=(0.2, 0.5, 0.3))
        y_pos -= 16

    # Page 1 Footer
    pdf.add_line(35, 45, 560, 45, stroke_rgb=(0.85, 0.85, 0.9), width=1)
    pdf.add_text("Page 1 of 2  •  AI-Powered Personal Finance Analyzer  •  CONFIDENTIAL & PROPRIETARY", 140, 32, size=7, font="F1", rgb=(0.5, 0.5, 0.55))

    # ==========================================
    # PAGE 2: Itemized Transaction Audit Trail
    # ==========================================
    pdf.new_page()

    # Page 2 Header Banner
    pdf.add_rect(35, 785, 525, 42, fill_rgb=(0.22, 0.20, 0.72))
    pdf.add_text("ITEMIZED INDIVIDUAL TRANSACTION AUDIT TRAIL", 48, 808, size=13, font="F2", rgb=(1, 1, 1))
    pdf.add_text(f"Account: {user.full_name}  •  Most Recent 25 Verified Records", 48, 794, size=9, font="F1", rgb=(0.85, 0.88, 1))

    # Ledger Table Header
    y_pos = 755
    pdf.add_rect(35, y_pos, 525, 18, fill_rgb=(0.25, 0.23, 0.85))
    pdf.add_text("Date", 43, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Type", 100, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Description / Merchant", 150, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Category", 320, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Payment Method", 420, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))
    pdf.add_text("Amount", 500, y_pos + 5, size=8, font="F2", rgb=(1, 1, 1))

    y_pos -= 18
    cat_names = {c.id: c.name for c in db.query(Category).filter(Category.user_id == user.id).all()}

    for i, t in enumerate(recent_txs):
        row_bg = (0.97, 0.98, 1.0) if i % 2 == 0 else (1.0, 1.0, 1.0)
        pdf.add_rect(35, y_pos - 2, 525, 17, fill_rgb=row_bg)
        
        pdf.add_text(str(t.date), 43, y_pos + 3, size=8, font="F1", rgb=(0.2, 0.2, 0.25))
        
        type_rgb = (0.08, 0.45, 0.22) if t.type == "income" else (0.75, 0.15, 0.15)
        pdf.add_text(t.type.upper(), 100, y_pos + 3, size=7, font="F2", rgb=type_rgb)
        
        desc_clean = (t.description or "Transaction")[:28]
        pdf.add_text(desc_clean, 150, y_pos + 3, size=8, font="F1", rgb=(0.1, 0.1, 0.15))
        
        cat_title = cat_names.get(t.category_id, "General")[:18]
        pdf.add_text(cat_title, 320, y_pos + 3, size=8, font="F1", rgb=(0.3, 0.3, 0.4))
        
        method = (t.payment_method or "Default")[:14]
        pdf.add_text(method, 420, y_pos + 3, size=8, font="F1", rgb=(0.4, 0.4, 0.5))
        
        prefix = "+" if t.type == "income" else "-"
        amt_str = f"{prefix}{curr} {t.amount:,.2f}"
        pdf.add_text(amt_str, 495, y_pos + 3, size=8, font="F2", rgb=type_rgb)
        
        y_pos -= 18

    # Page 2 Footer
    pdf.add_line(35, 45, 560, 45, stroke_rgb=(0.85, 0.85, 0.9), width=1)
    pdf.add_text("Page 2 of 2  •  AI-Powered Personal Finance Analyzer  •  System Generated Audit Record", 130, 32, size=7, font="F1", rgb=(0.5, 0.5, 0.55))

    return pdf.render()


# =====================================================================
# Enhanced Executive Printable HTML Financial Statement
# =====================================================================
def generate_html_report(user: User, db: Session, autoprint: bool = False) -> str:
    """Returns a print-ready executive financial statement with autoprint support."""
    summary = get_dashboard_summary(user=user, db=db)
    cats = get_category_breakdown(user_id=user.id, db=db)
    subs = detect_subscriptions(user_id=user.id, db=db)
    recent_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.date.desc())
        .limit(25)
        .all()
    )
    cat_names = {c.id: c.name for c in db.query(Category).filter(Category.user_id == user.id).all()}
    curr = user.currency

    cat_rows = "".join([
        f"<tr><td><strong>{c.category_name}</strong></td><td>{curr} {c.total_amount:,.2f}</td><td>{c.percentage_of_total:.1f}%</td><td>{c.transaction_count}</td></tr>"
        for c in cats
    ])

    sub_rows = "".join([
        f"<tr><td><strong>{s['merchant']}</strong></td><td>{s['category']}</td><td>{curr} {s['amount']:,.2f}/mo</td><td style='color:#DC2626; font-weight:700;'>{curr} {s['annual_cost']:,.2f}/yr</td><td>{s['suggestion']}</td></tr>"
        for s in subs["subscriptions"]
    ])

    tx_rows = "".join([
        f"<tr><td>{t.date}</td><td><span style='padding:2px 8px; border-radius:4px; font-size:11px; font-weight:700; background:{'#ECFDF5; color:#059669' if t.type == 'income' else '#FEF2F2; color:#DC2626'}'>{t.type.upper()}</span></td><td><strong>{t.description or 'Transaction'}</strong></td><td>{cat_names.get(t.category_id, 'General')}</td><td>{t.payment_method or 'Card'}</td><td style='font-weight:700; color:{'#059669' if t.type == 'income' else '#1E293B'}'>{( '+' if t.type == 'income' else '-' )}{curr} {t.amount:,.2f}</td></tr>"
        for t in recent_txs
    ])

    autoprint_script = """
    <script>
      window.addEventListener('load', () => {
        if (window.location.search.includes('autoprint=true')) {
          setTimeout(() => window.print(), 400);
        }
      });
    </script>
    """

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Financial Intelligence Statement - {user.full_name}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #1E293B; margin: 40px; background: #FFF; }}
    .header {{ border-bottom: 2px solid #4F46E5; padding-bottom: 16px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: flex-start; }}
    h1 {{ color: #0F172A; margin: 0 0 6px 0; font-size: 24px; letter-spacing: -0.5px; }}
    .badge {{ display: inline-block; padding: 4px 10px; background: #EEF2FF; color: #4F46E5; border-radius: 4px; font-size: 11px; font-weight: 700; margin-bottom: 8px; }}
    .meta {{ font-size: 13px; color: #64748B; line-height: 1.5; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 30px; }}
    .kpi-box {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 16px; }}
    .kpi-label {{ font-size: 11px; text-transform: uppercase; color: #64748B; font-weight: 700; letter-spacing: 0.5px; }}
    .kpi-val {{ font-size: 22px; font-weight: 800; color: #0F172A; margin-top: 6px; }}
    table {{ width: 100%; border-collapse: collapse; margin-bottom: 28px; font-size: 13px; }}
    th {{ background: #4F46E5; color: #FFFFFF; text-align: left; padding: 10px 12px; font-weight: 600; font-size: 12px; text-transform: uppercase; }}
    td {{ padding: 10px 12px; border-bottom: 1px solid #E2E8F0; }}
    tr:nth-child(even) {{ background: #F8FAFC; }}
    .footer {{ margin-top: 40px; padding-top: 16px; border-top: 1px solid #E2E8F0; font-size: 11px; color: #94A3B8; text-align: center; }}
    @media print {{
      body {{ margin: 0; padding: 20px; }}
      .no-print {{ display: none !important; }}
      @page {{ size: A4; margin: 12mm; }}
    }}
  </style>
</head>
<body>
  <div class="no-print" style="text-align: right; margin-bottom: 20px; display: flex; justify-content: flex-end; gap: 10px;">
    <a href="/api/analytics/export/pdf" download style="padding: 10px 18px; background: #059669; color: #FFF; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 13px;">📥 Download Pure PDF (.pdf)</a>
    <button onclick="window.print()" style="padding: 10px 18px; background: #4F46E5; color: #FFF; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 13px;">🖨️ Print / Save as PDF</button>
  </div>
  
  <div class="header">
    <div>
      <span class="badge">INDIVIDUAL FINANCIAL INTELLIGENCE STATEMENT</span>
      <h1>{user.full_name}</h1>
      <div class="meta">Account Email: <strong>{user.email}</strong></div>
      <div class="meta">Status: <strong>Verified User Account</strong></div>
    </div>
    <div style="text-align: right;">
      <div class="meta">Statement Date: <strong>{date.today().strftime("%B %d, %Y")}</strong></div>
      <div class="meta">Functional Currency: <strong>{curr}</strong></div>
      <div class="meta">Audit ID: <strong>FIN-{user.id:04d}-{date.today().strftime('%Y%m%d')}</strong></div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi-box">
      <div class="kpi-label">Total Verified Income</div>
      <div class="kpi-val" style="color: #059669;">{curr} {summary.total_income:,.2f}</div>
    </div>
    <div class="kpi-box">
      <div class="kpi-label">Total Verified Outflows</div>
      <div class="kpi-val" style="color: #DC2626;">{curr} {summary.total_expenses:,.2f}</div>
    </div>
    <div class="kpi-box">
      <div class="kpi-label">Net Surplus / Savings</div>
      <div class="kpi-val" style="color: #2563EB;">{curr} {summary.net_savings:,.2f}</div>
    </div>
    <div class="kpi-box">
      <div class="kpi-label">Savings Rate</div>
      <div class="kpi-val" style="color: #7C3AED;">{summary.savings_rate_percentage:.1f}%</div>
    </div>
  </div>

  <h3 style="font-size: 15px; margin: 24px 0 10px 0; color: #0F172A; text-transform: uppercase; letter-spacing: 0.5px;">1. Category Expenditure Distribution</h3>
  <table>
    <thead><tr><th>Category</th><th>Total Spend</th><th>Share of Expenses</th><th>Transactions</th></tr></thead>
    <tbody>{cat_rows}</tbody>
  </table>

  <h3 style="font-size: 15px; margin: 24px 0 10px 0; color: #0F172A; text-transform: uppercase; letter-spacing: 0.5px;">2. Recurring Subscriptions & Money Leaks ({curr} {subs['total_annual_commitment']:,.2f}/yr)</h3>
  <table>
    <thead><tr><th>Merchant</th><th>Category</th><th>Monthly Cost</th><th>Annual Outflow</th><th>Optimization Advice</th></tr></thead>
    <tbody>{sub_rows}</tbody>
  </table>

  <h3 style="font-size: 15px; margin: 24px 0 10px 0; color: #0F172A; text-transform: uppercase; letter-spacing: 0.5px;">3. Itemized Audit Ledger (Recent 25 Transactions)</h3>
  <table>
    <thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Category</th><th>Method</th><th>Amount</th></tr></thead>
    <tbody>{tx_rows}</tbody>
  </table>

  <div class="footer">
    AI-Powered Personal Finance Analyzer • Official Certified Statement • Generated on {datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")}
  </div>

  {autoprint_script}
</body>
</html>"""
