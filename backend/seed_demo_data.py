"""
seed_demo_data.py
Generates 6 months of realistic banking transactions for portfolio showcase.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from finance_app.database import SessionLocal, Base, engine
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.models.goal import Goal
from finance_app.auth.security import hash_password
from finance_app.routers.auth import seed_user_categories

def seed_database():
    print("=" * 60)
    print(" Seeding Demo Data for AI-Powered Personal Finance Analyzer")
    print("=" * 60)

    # Initialize tables
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    demo_email = "demo@finance.ai"
    existing = db.query(User).filter(User.email == demo_email).first()
    if existing:
        print(f"User '{demo_email}' already exists. Refreshing transactions & goals...")
        user = existing
        db.query(Transaction).filter(Transaction.user_id == user.id).delete()
        db.query(Goal).filter(Goal.user_id == user.id).delete()
        db.commit()
    else:
        user = User(
            email=demo_email,
            full_name="Alex Mercer",
            hashed_password=hash_password("DemoPassword2026!"),
            currency="USD"
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        seed_user_categories(db, user.id)
        print(f"Created demo user: {demo_email}")

    # Fetch user categories
    cats = {c.name: c for c in db.query(Category).filter(Category.user_id == user.id).all()}

    cat_salary = cats.get("Salary")
    cat_rent = cats.get("Housing & Rent")
    cat_groceries = cats.get("Groceries")
    cat_dining = cats.get("Food & Dining")
    cat_transport = cats.get("Transportation")
    cat_utilities = cats.get("Utilities & Bills")
    cat_entertainment = cats.get("Entertainment & Leisure")
    cat_subs = cats.get("Subscriptions")
    cat_shopping = cats.get("Shopping & Gadgets")

    transactions = []
    today = date.today()

    # Generate 6 full months of realistic activity
    for m in range(5, -1, -1):
        # Calculate month date (approx 30 days per month)
        m_start = today - timedelta(days=m * 30 + 20)

        # 1. Monthly Salary (Income)
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_salary.id if cat_salary else None,
            type="income",
            amount=6500.00,
            date=date(m_start.year, m_start.month, 1),
            description="Tech Systems Monthly Salary",
            payment_method="Direct Deposit"
        ))

        # 2. Monthly Rent (Essential fixed)
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_rent.id if cat_rent else None,
            type="expense",
            amount=1650.00,
            date=date(m_start.year, m_start.month, 2),
            description="Luxury Apartment Rent",
            payment_method="Bank Transfer",
            is_recurring=True
        ))

        # 3. Monthly Utilities
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_utilities.id if cat_utilities else None,
            type="expense",
            amount=145.50 + (m * 4.5),
            date=date(m_start.year, m_start.month, 5),
            description="Electric & Water Utility Bill",
            payment_method="Debit Card"
        ))

        # 4. Recurring Subscriptions
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_subs.id if cat_subs else None,
            type="expense",
            amount=19.99,
            date=date(m_start.year, m_start.month, 7),
            description="Netflix Premium 4K",
            payment_method="Credit Card",
            is_recurring=True
        ))
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_subs.id if cat_subs else None,
            type="expense",
            amount=11.99,
            date=date(m_start.year, m_start.month, 8),
            description="Spotify Duo Plan",
            payment_method="Credit Card",
            is_recurring=True
        ))

        # 5. Weekly Groceries (3-4 times per month)
        for d in [4, 11, 18, 25]:
            transactions.append(Transaction(
                user_id=user.id,
                category_id=cat_groceries.id if cat_groceries else None,
                type="expense",
                amount=round(85.0 + (d * 1.8), 2),
                date=date(m_start.year, m_start.month, min(d, 28)),
                description="Trader Joe's Supermarket",
                payment_method="Credit Card"
            ))

        # 6. Dining Out & Cafes
        for d in [6, 13, 20, 27]:
            transactions.append(Transaction(
                user_id=user.id,
                category_id=cat_dining.id if cat_dining else None,
                type="expense",
                amount=round(24.50 + (d * 0.9), 2),
                date=date(m_start.year, m_start.month, min(d, 28)),
                description="Downtown Bistro & Cafe",
                payment_method="Debit Card"
            ))

        # 7. Transportation / Fuel
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_transport.id if cat_transport else None,
            type="expense",
            amount=55.00,
            date=date(m_start.year, m_start.month, 10),
            description="Shell Gas Station Fuel",
            payment_method="Debit Card"
        ))
        transactions.append(Transaction(
            user_id=user.id,
            category_id=cat_transport.id if cat_transport else None,
            type="expense",
            amount=32.40,
            date=date(m_start.year, m_start.month, 22),
            description="Uber Ride Airport Express",
            payment_method="Credit Card"
        ))

    # Add a genuine statistically significant OUTLIER in Month 1 for Isolation Forest demonstration
    m_outlier = today - timedelta(days=25)
    transactions.append(Transaction(
        user_id=user.id,
        category_id=cat_shopping.id if cat_shopping else None,
        type="expense",
        amount=1480.00,
        date=m_outlier,
        description="Apple Store - MacBook Pro & Accessories",
        payment_method="Credit Card"
    ))

    # Add sample Savings Goals for the new Goals Tracker
    goals = [
        Goal(
            user_id=user.id,
            title="Emergency Fund (6 Months)",
            target_amount=15000.00,
            current_amount=9250.00,
            target_date=today + timedelta(days=240),
            category="Emergency",
            icon="shield",
            color="#10B981"
        ),
        Goal(
            user_id=user.id,
            title="Japan Autumn Vacation",
            target_amount=4500.00,
            current_amount=3150.00,
            target_date=today + timedelta(days=120),
            category="Travel",
            icon="plane",
            color="#06B6D4"
        ),
        Goal(
            user_id=user.id,
            title="Tech Gadget Upgrades Fund",
            target_amount=2000.00,
            current_amount=1400.00,
            target_date=today + timedelta(days=60),
            category="Gadgets",
            icon="laptop",
            color="#8B5CF6"
        ),
    ]
    db.add_all(goals)
    db.commit()

    print(f"Successfully seeded {len(transactions)} transactions and {len(goals)} savings goals.")
    print("=" * 60)
    print(" Demo Login Credentials:")
    print(f" Email:    {demo_email}")
    print(" Password: DemoPassword2026!")
    print("=" * 60)
    db.close()

if __name__ == "__main__":
    seed_database()
