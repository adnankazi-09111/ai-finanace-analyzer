import csv
import io
import math
from datetime import date
from typing import Optional, List, Annotated
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc

from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.auth.dependencies import get_current_user
from finance_app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    TransactionResponse,
    PaginatedTransactionsResponse,
    CategoryResponse,
    CSVImportResult,
    ReceiptScanResult,
)
from finance_app.config import settings
from finance_app.services.csv_parser import parse_csv_statement
from finance_app.services.currency import convert_amount
from finance_app.services.receipt_scanner import scan_receipt_bytes

ALLOWED_RECEIPT_EXTENSIONS = {".pdf", ".txt", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".bmp"}

router = APIRouter(prefix="/transactions", tags=["Transactions"])

def _format_transaction(t: Transaction) -> dict:
    """Helper to serialize a Transaction with embedded Category attributes."""
    return {
        "id": t.id,
        "user_id": t.user_id,
        "category_id": t.category_id,
        "category_name": t.category.name if t.category else "Uncategorized",
        "category_color": t.category.color if t.category else "#6B7280",
        "category_icon": t.category.icon if t.category else "tag",
        "type": t.type,
        "amount": t.amount,
        "date": t.date,
        "description": t.description,
        "payment_method": t.payment_method,
        "is_recurring": t.is_recurring,
        "is_tax_deductible": bool(getattr(t, "is_tax_deductible", False)),
        "created_at": t.created_at,
    }


def _tx_signature(tx_date: date, amount: float, tx_type: str, description: str) -> tuple:
    return (tx_date, round(float(amount), 2), tx_type, " ".join(description.strip().lower().split()))


@router.get("/categories/list", response_model=List[CategoryResponse])
def get_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves all categories available to the authenticated user."""
    return db.query(Category).filter(
        (Category.user_id == current_user.id) | (Category.user_id == None)
    ).order_by(Category.name.asc()).all()


def _apply_tx_filters(
    query,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[int] = None,
    type: Optional[str] = None,
    search: Optional[str] = None,
    tax_deductible_only: Optional[bool] = None,
):
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    if end_date:
        query = query.filter(Transaction.date <= end_date)
    if category_id:
        query = query.filter(Transaction.category_id == category_id)
    if type:
        query = query.filter(Transaction.type == type)
    if search and isinstance(search, str):
        query = query.filter(Transaction.description.ilike(f"%{search.strip()}%"))
    if tax_deductible_only:
        query = query.filter(Transaction.is_tax_deductible == True)
    return query


@router.get("", response_model=PaginatedTransactionsResponse)
def list_transactions(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[int] = None,
    type: Annotated[Optional[str], Query(pattern="^(income|expense)$")] = None,
    search: Optional[str] = None,
    tax_deductible_only: Optional[bool] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lists transactions with filters, search, and pagination."""
    if not isinstance(type, str):
        type = None
    if not isinstance(page, int):
        page = 1
    if not isinstance(page_size, int):
        page_size = 20
    if not isinstance(tax_deductible_only, bool):
        tax_deductible_only = None

    query = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    query = _apply_tx_filters(query, start_date, end_date, category_id, type, search, tax_deductible_only)

    total = query.count()
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    records = query.order_by(desc(Transaction.date), desc(Transaction.id))\
                   .offset((page - 1) * page_size)\
                   .limit(page_size)\
                   .all()

    return {
        "items": [_format_transaction(t) for t in records],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages
    }


@router.get("/export/csv")
def export_transactions_csv(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[int] = None,
    type: Annotated[Optional[str], Query(pattern="^(income|expense)$")] = None,
    search: Optional[str] = None,
    tax_deductible_only: Optional[bool] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Exports filtered transactions to a clean CSV file."""
    if not isinstance(type, str):
        type = None
    if not isinstance(tax_deductible_only, bool):
        tax_deductible_only = None

    query = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    query = _apply_tx_filters(query, start_date, end_date, category_id, type, search, tax_deductible_only)
    records = query.order_by(desc(Transaction.date), desc(Transaction.id)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Description", "Category", "Type", "Amount", "Payment Method", "Tax Deductible"])
    for t in records:
        signed_amt = t.amount if t.type == "income" else -t.amount
        writer.writerow([
            t.date.isoformat(),
            t.description,
            t.category.name if t.category else "Uncategorized",
            t.type,
            f"{signed_amt:.2f}",
            t.payment_method,
            "Yes" if getattr(t, "is_tax_deductible", False) else "No",
        ])

    csv_bytes = io.BytesIO(buf.getvalue().encode("utf-8"))
    return StreamingResponse(
        csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=transactions_export.csv"}
    )


@router.post("/scan-receipt", response_model=ReceiptScanResult)
async def scan_receipt_upload(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Extracts merchant, amount, date, category, and tax flag from an uploaded PDF, text, or photo receipt."""
    filename = (file.filename or "receipt").strip()
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_RECEIPT_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported receipt format '{ext}'. Supported: PDF, PNG, JPG, WEBP, BMP, TXT, CSV.",
        )

    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded receipt file is empty.")
    if len(content_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Receipt file exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    result = scan_receipt_bytes(
        content_bytes=content_bytes,
        filename=filename,
        user_id=current_user.id,
        db=db,
    )
    return result


@router.post("", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(
    tx_data: TransactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Creates a new financial transaction for the authenticated user."""
    if tx_data.category_id:
        category = db.query(Category).filter(
            Category.id == tx_data.category_id,
            (Category.user_id == current_user.id) | (Category.user_id == None)
        ).first()
        if not category:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected category does not exist or does not belong to your account."
            )

    final_amount = tx_data.amount
    desc_text = tx_data.description.strip()
    if tx_data.input_currency and tx_data.input_currency.upper() != current_user.currency.upper():
        final_amount = convert_amount(tx_data.amount, tx_data.input_currency, current_user.currency)
        desc_text = f"{desc_text} ({tx_data.input_currency.upper()} {tx_data.amount:.2f})"

    new_tx = Transaction(
        user_id=current_user.id,
        category_id=tx_data.category_id,
        type=tx_data.type,
        amount=round(final_amount, 2),
        date=tx_data.date,
        description=desc_text[:255],
        payment_method=tx_data.payment_method or "Debit Card",
        is_recurring=tx_data.is_recurring or False,
        is_tax_deductible=bool(tx_data.is_tax_deductible or False),
    )
    db.add(new_tx)
    db.commit()
    db.refresh(new_tx)

    return _format_transaction(new_tx)


@router.get("/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetches details for a specific transaction."""
    tx = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.user_id == current_user.id
    ).first()

    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found."
        )

    return _format_transaction(tx)


@router.put("/{transaction_id}", response_model=TransactionResponse)
def update_transaction(
    transaction_id: int,
    update_data: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Updates fields of an existing transaction."""
    tx = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.user_id == current_user.id
    ).first()

    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found."
        )

    if update_data.amount is not None:
        tx.amount = round(update_data.amount, 2)
    if update_data.type is not None:
        tx.type = update_data.type
    if update_data.date is not None:
        tx.date = update_data.date
    if update_data.description is not None:
        tx.description = update_data.description.strip()
    if update_data.category_id is not None:
        category = db.query(Category).filter(
            Category.id == update_data.category_id,
            (Category.user_id == current_user.id) | (Category.user_id == None)
        ).first()
        if not category:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected category is invalid."
            )
        tx.category_id = update_data.category_id
    if update_data.payment_method is not None:
        tx.payment_method = update_data.payment_method
    if update_data.is_recurring is not None:
        tx.is_recurring = update_data.is_recurring
    if update_data.is_tax_deductible is not None:
        tx.is_tax_deductible = update_data.is_tax_deductible

    db.commit()
    db.refresh(tx)

    return _format_transaction(tx)


@router.delete("/{transaction_id}")
def delete_transaction(
    transaction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Deletes a transaction."""
    tx = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.user_id == current_user.id
    ).first()

    if not tx:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found."
        )

    db.delete(tx)
    db.commit()

    return {"message": "Transaction deleted successfully.", "id": transaction_id}


def import_csv_text(
    content_str: str,
    allow_duplicates: bool,
    user_id: int,
    db: Session,
) -> dict:
    """Parses CSV text and inserts non-duplicate transactions unless allow_duplicates is True."""
    parsed_txs, errors = parse_csv_statement(
        csv_content=content_str,
        user_id=user_id,
        db=db
    )

    duplicate_skipped = 0
    to_insert: List[Transaction] = []

    if allow_duplicates:
        to_insert = parsed_txs
    else:
        existing_sigs = {
            _tx_signature(t.date, t.amount, t.type, t.description)
            for t in db.query(Transaction).filter(Transaction.user_id == user_id).all()
        }
        for tx in parsed_txs:
            sig = _tx_signature(tx.date, tx.amount, tx.type, tx.description)
            if sig in existing_sigs:
                duplicate_skipped += 1
            else:
                existing_sigs.add(sig)
                to_insert.append(tx)

    if to_insert:
        db.add_all(to_insert)
        db.commit()

    return {
        "inserted_count": len(to_insert),
        "skipped_count": len(errors),
        "duplicate_skipped_count": duplicate_skipped,
        "errors": errors[:50]
    }


@router.post("/upload-csv", response_model=CSVImportResult)
async def upload_csv_statement(
    file: UploadFile = File(...),
    allow_duplicates: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Uploads and parses a CSV bank statement, guarding against duplicate imports.
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file format. Please upload a standard .csv bank statement."
        )

    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty."
        )
    if len(content_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"CSV file exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB."
        )
    try:
        content_str = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            content_str = content_bytes.decode("latin1")
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not decode the CSV file. Please ensure it is saved in UTF-8 format."
            )

    return import_csv_text(
        content_str=content_str,
        allow_duplicates=allow_duplicates,
        user_id=current_user.id,
        db=db,
    )
