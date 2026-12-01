from fastapi import APIRouter, Depends, HTTPException, status, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from finance_app.database import get_db
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.models.goal import Goal
from finance_app.models.budget import Budget
from finance_app.models.wealth import AccountItem
from finance_app.schemas.auth import UserRegister, UserLogin, UserResponse, TokenResponse
from finance_app.auth.security import hash_password, verify_password, create_access_token
from finance_app.auth.dependencies import get_current_user
from finance_app.services.currency import get_currency_catalog, is_supported_currency, convert_amount

router = APIRouter(prefix="/auth", tags=["Authentication"])

DEFAULT_CATEGORIES = [
    # Expenses
    {"name": "Housing & Rent", "type": "expense", "icon": "home", "color": "#EF4444"},
    {"name": "Food & Dining", "type": "expense", "icon": "utensils", "color": "#F59E0B"},
    {"name": "Groceries", "type": "expense", "icon": "shopping-cart", "color": "#10B981"},
    {"name": "Transportation", "type": "expense", "icon": "car", "color": "#3B82F6"},
    {"name": "Utilities & Bills", "type": "expense", "icon": "bolt", "color": "#6366F1"},
    {"name": "Entertainment & Leisure", "type": "expense", "icon": "film", "color": "#EC4899"},
    {"name": "Healthcare & Wellness", "type": "expense", "icon": "heart", "color": "#14B8A6"},
    {"name": "Shopping & Gadgets", "type": "expense", "icon": "gift", "color": "#8B5CF6"},
    {"name": "Subscriptions", "type": "expense", "icon": "repeat", "color": "#F97316"},
    {"name": "Miscellaneous", "type": "expense", "icon": "archive", "color": "#6B7280"},
    # Income
    {"name": "Salary", "type": "income", "icon": "briefcase", "color": "#10B981"},
    {"name": "Investments & Dividends", "type": "income", "icon": "trending-up", "color": "#06B6D4"},
    {"name": "Freelance & Consulting", "type": "income", "icon": "laptop", "color": "#8B5CF6"},
    {"name": "Other Income", "type": "income", "icon": "plus-circle", "color": "#64748B"},
]

def seed_user_categories(db: Session, user_id: int):
    """Initializes default categories for a newly registered user."""
    categories_to_insert = [
        Category(
            user_id=user_id,
            name=cat["name"],
            type=cat["type"],
            icon=cat["icon"],
            color=cat["color"],
            is_default=True
        )
        for cat in DEFAULT_CATEGORIES
    ]
    db.add_all(categories_to_insert)
    db.commit()

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: UserRegister, response: Response = None, db: Session = Depends(get_db)):
    """Registers a new user, hashes password, seeds default categories, and issues JWT."""
    normalized_email = user_data.email.strip().lower()
    
    # Check if email is already taken
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists."
        )

    # Create new user
    new_user = User(
        email=normalized_email,
        full_name=user_data.full_name.strip(),
        hashed_password=hash_password(user_data.password),
        currency=user_data.currency.upper()
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Seed default category set
    seed_user_categories(db, new_user.id)

    # Generate JWT access token
    token = create_access_token(data={"sub": new_user.email, "user_id": new_user.id})

    # Set cookie for direct browser file downloads/print tabs
    if response:
        response.set_cookie(key="access_token", value=token, max_age=86400 * 14, path="/", samesite="lax")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": new_user
    }

@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin, response: Response = None, db: Session = Depends(get_db)):
    """Authenticates credentials and returns a secure JWT access token."""
    normalized_email = credentials.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password. Please verify your credentials."
        )

    token = create_access_token(data={"sub": user.email, "user_id": user.id})

    # Set cookie for direct browser file downloads/print tabs
    if response:
        response.set_cookie(key="access_token", value=token, max_age=86400 * 14, path="/", samesite="lax")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }

class PasswordResetRequest(BaseModel):
    email: str = Field(..., description="Registered account email address")
    new_password: str = Field(..., min_length=6, max_length=128)


@router.post("/reset-password", response_model=TokenResponse)
def reset_password(
    payload: PasswordResetRequest,
    response: Response = None,
    db: Session = Depends(get_db),
):
    """Updates password for an existing account in local SQLite/DB and returns a fresh session token."""
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with that email address. Please check your spelling or create an account.",
        )

    user.hashed_password = hash_password(payload.new_password)
    db.commit()
    db.refresh(user)

    token = create_access_token(data={"sub": user.email, "user_id": user.id})
    if response:
        response.set_cookie(key="access_token", value=token, max_age=86400 * 14, path="/", samesite="lax")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user,
    }


@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    """Returns the authenticated user's profile."""
    return current_user


class CurrencyPreferenceRequest(BaseModel):
    currency: str = Field(..., min_length=3, max_length=10)
    convert_existing: bool = True


@router.get("/currencies")
def list_supported_currencies():
    """Returns supported currencies and reference FX conversion rates."""
    return get_currency_catalog()


@router.put("/currency", response_model=UserResponse)
def update_user_currency(
    payload: CurrencyPreferenceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates user's preferred currency and optionally FX-converts existing records."""
    new_curr = payload.currency.strip().upper()
    if not is_supported_currency(new_curr):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported currency code '{new_curr}'."
        )

    old_curr = (current_user.currency or "USD").strip().upper()
    if payload.convert_existing and old_curr != new_curr:
        for t in db.query(Transaction).filter(Transaction.user_id == current_user.id).all():
            t.amount = convert_amount(t.amount, old_curr, new_curr)
        for b in db.query(Budget).filter(Budget.user_id == current_user.id).all():
            b.monthly_limit = convert_amount(b.monthly_limit, old_curr, new_curr)
        for g in db.query(Goal).filter(Goal.user_id == current_user.id).all():
            g.target_amount = convert_amount(g.target_amount, old_curr, new_curr)
            g.current_amount = convert_amount(g.current_amount, old_curr, new_curr)
        for item in db.query(AccountItem).filter(AccountItem.user_id == current_user.id).all():
            item.balance = convert_amount(item.balance, old_curr, new_curr)
            item.min_payment = convert_amount(item.min_payment, old_curr, new_curr)

    current_user.currency = new_curr
    db.commit()
    db.refresh(current_user)
    return current_user
