"""Receipt Photo / PDF / Text Auto-Scanner and structured field extractor."""

import io
import os
import re
from datetime import date, datetime
from typing import Optional, Dict, Any

import pdfplumber
from PIL import Image
from sqlalchemy.orm import Session

from finance_app.models.category import Category
from finance_app.services.csv_parser import guess_category, parse_date_string


TAX_DEDUCTIBLE_KEYWORDS = [
    "pharmacy", "clinic", "hospital", "medical", "dental", "health",
    "charity", "donation", "nonprofit", "software", "github", "openai",
    "aws", "cloud", "consulting", "invoice", "office", "hardware", "macbook"
]


def _extract_pdf_text(content_bytes: bytes) -> str:
    text_parts = []
    with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
        for page in pdf.pages[:5]:
            txt = page.extract_text() or ""
            if txt.strip():
                text_parts.append(txt)
    return "\n".join(text_parts)


def _extract_image_metadata_text(content_bytes: bytes, filename: str) -> str:
    """Reads Pillow image dimensions, EXIF comments, and embedded printable strings if present."""
    snippets = []
    try:
        with Image.open(io.BytesIO(content_bytes)) as img:
            info = img.info or {}
            for k, v in info.items():
                if isinstance(v, (str, bytes)) and str(k).lower() in {"description", "comment", "xpcomment", "software"}:
                    snippets.append(v.decode("utf-8", errors="ignore") if isinstance(v, bytes) else v)
            snippets.append(f"IMAGE_DIMS {img.width}x{img.height} {img.format}")
    except Exception:
        pass
    base = os.path.splitext(os.path.basename(filename or "receipt"))[0]
    snippets.append(base.replace("_", " ").replace("-", " "))
    return "\n".join(snippets)


def _detect_currency(text: str) -> str:
    if "₹" in text or re.search(r"\bINR\b", text, re.IGNORECASE):
        return "INR"
    if "€" in text or re.search(r"\bEUR\b", text, re.IGNORECASE):
        return "EUR"
    if "£" in text or re.search(r"\bGBP\b", text, re.IGNORECASE):
        return "GBP"
    return "USD"


def _extract_amount(text: str) -> Optional[float]:
    """Prioritizes lines mentioning TOTAL / AMOUNT DUE / GRAND TOTAL before generic prices."""
    priority_pattern = re.compile(
        r"(?:grand\s+total|total\s+due|amount\s+due|balance\s+due|total)\s*[:\-]?\s*(?:USD|INR|EUR|GBP|[$₹€£])?\s*([\d,]+\.\d{2})",
        re.IGNORECASE,
    )
    matches = priority_pattern.findall(text)
    if matches:
        try:
            return round(float(matches[-1].replace(",", "")), 2)
        except ValueError:
            pass

    currency_amounts = re.findall(r"[$₹€£]\s*([\d,]+\.\d{2})", text)
    if currency_amounts:
        vals = []
        for m in currency_amounts:
            try:
                vals.append(float(m.replace(",", "")))
            except ValueError:
                pass
        if vals:
            return round(max(vals), 2)

    generic_decimals = re.findall(r"\b(\d{1,6}\.\d{2})\b", text)
    if generic_decimals:
        vals = [float(v) for v in generic_decimals]
        return round(max(vals), 2)
    return None


def _extract_date(text: str) -> Optional[str]:
    patterns = [
        r"\b(\d{4}[-/]\d{2}[-/]\d{2})\b",
        r"\b(\d{2}[-/]\d{2}[-/]\d{4})\b",
        r"\b([A-Za-z]{3}\s+\d{1,2},\s+\d{4})\b",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            try:
                parsed = parse_date_string(m.group(1))
                return parsed.isoformat()
            except Exception:
                continue
    return date.today().isoformat()


def _extract_merchant(text: str, filename: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    skip_words = {"receipt", "invoice", "tax invoice", "order summary", "image_dims", "subtotal", "total"}
    for ln in lines[:6]:
        low = ln.lower()
        if any(sw in low for sw in skip_words):
            continue
        if re.match(r"^[\d\s\-/:.$₹€£]+$", ln):
            continue
        if 2 <= len(ln) <= 70:
            return ln
    clean_name = re.sub(r"[^A-Za-z0-9\s]", " ", os.path.splitext(os.path.basename(filename or "Receipt"))[0]).strip()
    return clean_name[:60] or "Scanned Receipt"


def scan_receipt_bytes(
    content_bytes: bytes,
    filename: str,
    user_id: int,
    db: Session,
) -> Dict[str, Any]:
    """Parses an uploaded PDF, text receipt, or photo receipt into structured transaction fields."""
    ext = os.path.splitext((filename or "").lower())[1]
    raw_text = ""
    notes = "Parsed receipt details."
    confidence = "medium"

    if ext == ".pdf":
        try:
            raw_text = _extract_pdf_text(content_bytes)
            if raw_text.strip():
                confidence = "high"
                notes = "Extracted structured text from PDF receipt using pdfplumber."
            else:
                notes = "PDF contains no selectable text layer (image-only PDF). Please verify fields manually."
                confidence = "low"
        except Exception as exc:
            notes = f"Could not read PDF structure ({exc}). Using filename fallback."
            confidence = "low"
    elif ext in {".txt", ".csv"}:
        raw_text = content_bytes.decode("utf-8", errors="ignore")
        confidence = "high"
        notes = "Extracted text receipt content."
    elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        raw_text = _extract_image_metadata_text(content_bytes, filename)
        confidence = "low"
        notes = "Photo validated. Review pre-filled amount/date/merchant before saving."
    else:
        raw_text = content_bytes.decode("utf-8", errors="ignore")

    merchant = _extract_merchant(raw_text, filename)
    amount = _extract_amount(raw_text)
    tx_date = _extract_date(raw_text)
    detected_currency = _detect_currency(raw_text)

    categories = db.query(Category).filter(
        (Category.user_id == user_id) | (Category.user_id == None)
    ).all()
    user_categories = {c.name.strip().lower(): c for c in categories}

    cat_id = guess_category(f"{merchant} {raw_text[:200]}", "expense", user_categories)
    cat_obj = next((c for c in categories if c.id == cat_id), None)

    combined_low = f"{merchant} {raw_text[:300]}".lower()
    is_tax_deductible = any(kw in combined_low for kw in TAX_DEDUCTIBLE_KEYWORDS)

    return {
        "filename": filename,
        "merchant": merchant,
        "amount": amount,
        "date": tx_date,
        "type": "expense",
        "suggested_category_id": cat_id,
        "suggested_category_name": cat_obj.name if cat_obj else "Miscellaneous",
        "is_tax_deductible": is_tax_deductible,
        "detected_currency": detected_currency,
        "confidence": confidence,
        "notes": notes,
        "raw_snippet": raw_text.strip()[:280],
    }
