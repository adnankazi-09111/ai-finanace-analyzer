from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field

# Category Schemas
class CategoryResponse(BaseModel):
    id: int
    name: str
    type: str  # 'income' or 'expense'
    icon: str
    color: str
    is_default: bool

    class Config:
        from_attributes = True

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    type: str = Field(..., pattern="^(income|expense)$")
    icon: Optional[str] = "tag"
    color: Optional[str] = "#4F46E5"

# Transaction Schemas
class TransactionCreate(BaseModel):
    amount: float = Field(..., gt=0, description="Transaction amount must be strictly greater than 0")
    type: str = Field(..., pattern="^(income|expense)$")
    date: date
    description: str = Field(..., min_length=1, max_length=255)
    category_id: Optional[int] = None
    payment_method: Optional[str] = Field(default="Debit Card", max_length=50)
    is_recurring: Optional[bool] = False
    is_tax_deductible: Optional[bool] = False
    input_currency: Optional[str] = Field(default=None, max_length=10)

class TransactionUpdate(BaseModel):
    amount: Optional[float] = Field(None, gt=0)
    type: Optional[str] = Field(None, pattern="^(income|expense)$")
    date: Optional[date] = None
    description: Optional[str] = Field(None, min_length=1, max_length=255)
    category_id: Optional[int] = None
    payment_method: Optional[str] = Field(None, max_length=50)
    is_recurring: Optional[bool] = None
    is_tax_deductible: Optional[bool] = None

class TransactionResponse(BaseModel):
    id: int
    user_id: int
    category_id: Optional[int]
    category_name: Optional[str] = None
    category_color: Optional[str] = None
    category_icon: Optional[str] = None
    type: str
    amount: float
    date: date
    description: str
    payment_method: str
    is_recurring: bool
    is_tax_deductible: bool = False
    created_at: datetime

    class Config:
        from_attributes = True

class PaginatedTransactionsResponse(BaseModel):
    items: List[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

class CSVImportResult(BaseModel):
    inserted_count: int
    skipped_count: int
    duplicate_skipped_count: int = 0
    errors: List[str]

class ReceiptScanResult(BaseModel):
    filename: str
    merchant: str
    amount: Optional[float] = None
    date: Optional[str] = None
    type: str = "expense"
    suggested_category_id: Optional[int] = None
    suggested_category_name: Optional[str] = None
    is_tax_deductible: bool = False
    detected_currency: str = "USD"
    confidence: str = "medium"
    notes: str = ""
    raw_snippet: str = ""
