import csv
import io
import re
from datetime import datetime, date
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction

# Common column header synonyms
DATE_SYNONYMS = ["date", "txn date", "transaction date", "posted date", "booking date", "value date"]
AMOUNT_SYNONYMS = ["amount", "txn amount", "transaction amount", "value", "net amount", "total"]
DEBIT_SYNONYMS = ["debit", "withdrawal", "paid out", "expense", "spent", "charge"]
CREDIT_SYNONYMS = ["credit", "deposit", "paid in", "income", "received"]
DESC_SYNONYMS = ["description", "desc", "memo", "details", "narrative", "payee", "transaction details", "merchant", "name"]
CATEGORY_SYNONYMS = ["category", "tag", "classification", "group"]
TYPE_SYNONYMS = ["type", "transaction type", "dr/cr", "cr/dr"]
TAX_SYNONYMS = ["tax deductible", "tax_deductible", "deductible", "tax"]

# Intelligent keyword classifier for category fallback
KEYWORD_CATEGORY_MAP = {
    "Housing & Rent": ["rent", "mortgage", "apartment", "landlord", "hoa", "lease"],
    "Food & Dining": ["restaurant", "cafe", "coffee", "starbucks", "mcdonald", "burger", "pizza", "dining", "bar", "chipotle", "subway", "bakery"],
    "Groceries": ["grocery", "supermarket", "walmart", "costco", "whole foods", "trader joe", "kroger", "safeway", "aldi", "target grocery"],
    "Transportation": ["uber", "lyft", "fuel", "gas", "shell", "chevron", "transit", "metro", "train", "parking", "toll", "airline", "flight"],
    "Utilities & Bills": ["electric", "water", "utility", "power", "energy", "internet", "broadband", "verizon", "at&t", "t-mobile", "trash"],
    "Entertainment & Leisure": ["netflix", "spotify", "hulu", "disney", "cinema", "movie", "theater", "game", "steam", "playstation", "concert"],
    "Healthcare & Wellness": ["pharmacy", "hospital", "clinic", "health", "dental", "doctor", "cvs", "walgreens", "gym", "fitness"],
    "Shopping & Gadgets": ["amazon", "apple", "target", "best buy", "clothing", "zara", "nike", "gadget", "electronics", "mall"],
    "Subscriptions": ["subscription", "patreon", "medium", "cloud", "aws", "github", "chatgpt", "openai"],
    "Salary": ["salary", "payroll", "employer", "wages", "direct dep", "stipend"],
    "Investments & Dividends": ["dividend", "fidelity", "vanguard", "robinhood", "schwab", "crypto", "interest", "stock"],
    "Freelance & Consulting": ["freelance", "upwork", "fiverr", "client payment", "consulting", "invoice"]
}

def clean_amount(val: Any) -> float:
    """Strips currency symbols, commas, and whitespace, returning float."""
    if val is None:
        raise ValueError("Empty amount")
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    s = re.sub(r"[^\d.-]", "", s)
    if not s or s == "-":
        raise ValueError("Invalid amount format")
    return float(s)

def parse_date_string(date_str: str) -> date:
    """Attempts parsing multiple standard financial date representations."""
    clean = str(date_str).strip()
    # Try ISO first (YYYY-MM-DD)
    for fmt in (
        "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d",
        "%d-%m-%Y", "%m-%d-%Y", "%d.%m.%Y", "%Y.%m.%d",
        "%b %d, %Y", "%d %b %Y", "%Y-%m-%d %H:%M:%S"
    ):
        try:
            return datetime.strptime(clean, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unable to parse date: '{date_str}'")

def guess_category(description: str, tx_type: str, user_categories: Dict[str, Category]) -> Optional[int]:
    """Infers category using keyword matching against user's categories."""
    desc_lower = description.lower()
    
    # 1. Match against keyword rules
    for cat_name, keywords in KEYWORD_CATEGORY_MAP.items():
        if any(kw in desc_lower for kw in keywords):
            # Check if this category exists in user's categories
            for u_cat_name, cat in user_categories.items():
                if cat_name.lower() in u_cat_name.lower() or u_cat_name.lower() in cat_name.lower():
                    return cat.id
                    
    # 2. Fallback category based on type
    fallback_name = "Salary" if tx_type == "income" else "Miscellaneous"
    for u_cat_name, cat in user_categories.items():
        if fallback_name.lower() in u_cat_name.lower():
            return cat.id

    # If all else fails, pick first category matching type
    for cat in user_categories.values():
        if cat.type == tx_type:
            return cat.id
            
    return None

def parse_csv_statement(
    csv_content: str,
    user_id: int,
    db: Session
) -> Tuple[List[Transaction], List[str]]:
    """
    Parses a CSV bank statement string, auto-detects columns, normalizes
    values, maps categories, and produces Transaction model instances.
    """
    # Load user's categories into a lookup dictionary
    categories = db.query(Category).filter(
        (Category.user_id == user_id) | (Category.user_id == None)
    ).all()
    user_categories = {c.name.strip().lower(): c for c in categories}

    reader = csv.reader(io.StringIO(csv_content.strip()))
    rows = list(reader)
    if not rows:
        return [], ["The provided CSV file is completely empty."]

    # Find header row (skips initial bank preamble metadata if any)
    header_idx = -1
    col_map = {}
    
    for idx, row in enumerate(rows[:10]):
        norm_row = [str(cell).strip().lower() for cell in row]
        has_date = any(any(syn in cell for syn in DATE_SYNONYMS) for cell in norm_row)
        has_amount = any(
            any(syn in cell for syn in AMOUNT_SYNONYMS + DEBIT_SYNONYMS + CREDIT_SYNONYMS)
            for cell in norm_row
        )
        if has_date and has_amount:
            header_idx = idx
            for c_idx, cell in enumerate(norm_row):
                # Date
                if any(syn == cell or syn in cell for syn in DATE_SYNONYMS):
                    col_map["date"] = c_idx
                # Description
                elif any(syn == cell or syn in cell for syn in DESC_SYNONYMS):
                    col_map["description"] = c_idx
                # Explicit Debit / Credit columns
                elif any(syn == cell for syn in DEBIT_SYNONYMS):
                    col_map["debit"] = c_idx
                elif any(syn == cell for syn in CREDIT_SYNONYMS):
                    col_map["credit"] = c_idx
                # Unified Amount column
                elif any(syn == cell or syn in cell for syn in AMOUNT_SYNONYMS):
                    col_map["amount"] = c_idx
                # Category column
                elif any(syn == cell for syn in CATEGORY_SYNONYMS):
                    col_map["category"] = c_idx
                # Type column
                elif any(syn == cell for syn in TYPE_SYNONYMS):
                    col_map["type"] = c_idx
                # Tax Deductible column
                elif any(syn == cell or syn in cell for syn in TAX_SYNONYMS):
                    col_map["tax"] = c_idx
            break

    if header_idx == -1 or "date" not in col_map:
        return [], ["Could not identify required CSV header columns ('Date', 'Amount', 'Description')."]

    transactions: List[Transaction] = []
    errors: List[str] = []

    for row_idx, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if not row or not any(row):
            continue  # Skip blank lines

        try:
            # 1. Parse Date
            date_raw = row[col_map["date"]]
            tx_date = parse_date_string(date_raw)

            # 2. Parse Description
            tx_desc = "Transaction"
            if "description" in col_map and col_map["description"] < len(row):
                d_val = row[col_map["description"]].strip()
                if d_val:
                    tx_desc = d_val

            # 3. Parse Amount and Type
            tx_amount = 0.0
            tx_type = "expense"

            if "debit" in col_map and "credit" in col_map:
                debit_val = row[col_map["debit"]].strip() if col_map["debit"] < len(row) else ""
                credit_val = row[col_map["credit"]].strip() if col_map["credit"] < len(row) else ""
                if debit_val and debit_val != "0":
                    tx_amount = abs(clean_amount(debit_val))
                    tx_type = "expense"
                elif credit_val and credit_val != "0":
                    tx_amount = abs(clean_amount(credit_val))
                    tx_type = "income"
                else:
                    errors.append(f"Row {row_idx}: Both Debit and Credit are zero or empty. Skipped.")
                    continue
            elif "amount" in col_map:
                raw_amt = clean_amount(row[col_map["amount"]])
                if raw_amt < 0:
                    tx_type = "expense"
                    tx_amount = abs(raw_amt)
                else:
                    # Check explicit type column if present
                    if "type" in col_map and col_map["type"] < len(row):
                        t_val = row[col_map["type"]].strip().lower()
                        tx_type = "income" if any(w in t_val for w in ["cr", "credit", "income", "deposit"]) else "expense"
                    else:
                        tx_type = "income" if raw_amt > 0 else "expense"
                    tx_amount = abs(raw_amt)
            else:
                errors.append(f"Row {row_idx}: No valid amount column identified. Skipped.")
                continue

            if tx_amount <= 0:
                errors.append(f"Row {row_idx}: Transaction amount must be positive. Skipped.")
                continue

            # 4. Resolve Category
            category_id = None
            if "category" in col_map and col_map["category"] < len(row):
                csv_cat_name = row[col_map["category"]].strip().lower()
                if csv_cat_name in user_categories:
                    category_id = user_categories[csv_cat_name].id
                else:
                    # Match partial
                    for u_name, cat in user_categories.items():
                        if u_name in csv_cat_name or csv_cat_name in u_name:
                            category_id = cat.id
                            break

            if not category_id:
                category_id = guess_category(tx_desc, tx_type, user_categories)

            is_tax_deductible = False
            if "tax" in col_map and col_map["tax"] < len(row):
                tax_val = row[col_map["tax"]].strip().lower()
                is_tax_deductible = tax_val in {"yes", "true", "1", "y", "deductible"}

            tx = Transaction(
                user_id=user_id,
                category_id=category_id,
                type=tx_type,
                amount=round(tx_amount, 2),
                date=tx_date,
                description=tx_desc,
                payment_method="Bank Statement Import",
                is_recurring=False,
                is_tax_deductible=is_tax_deductible,
            )
            transactions.append(tx)

        except Exception as e:
            errors.append(f"Row {row_idx}: Parse error - {str(e)}")

    return transactions, errors
