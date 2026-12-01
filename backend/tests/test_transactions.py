import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.database import Base
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.auth.security import hash_password
from finance_app.schemas.transaction import TransactionCreate, TransactionUpdate
from finance_app.routers.transactions import (
    create_transaction,
    list_transactions,
    get_transaction,
    update_transaction,
    delete_transaction,
    get_categories
)
from finance_app.services.csv_parser import parse_csv_statement

TEST_DB_FILE = BACKEND_DIR / "test_transactions.db"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_FILE.as_posix()}"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
    expire_on_commit=False
)

class TestTransactionsModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        user_a = User(
            email="alice@example.com",
            full_name="Alice Green",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        user_b = User(
            email="bob@example.com",
            full_name="Bob Stone",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        db.add_all([user_a, user_b])
        db.commit()

        cls.user_a_id = user_a.id
        cls.user_b_id = user_b.id

        # Seed categories for User A
        cat_groceries = Category(user_id=user_a.id, name="Groceries", type="expense", color="#10B981")
        cat_salary = Category(user_id=user_a.id, name="Salary", type="income", color="#3B82F6")
        db.add_all([cat_groceries, cat_salary])
        db.commit()

        cls.cat_groceries_id = cat_groceries.id
        cls.cat_salary_id = cat_salary.id
        db.close()

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        if TEST_DB_FILE.exists():
            try:
                TEST_DB_FILE.unlink()
            except Exception:
                pass

    def setUp(self):
        self.db = TestingSessionLocal()
        self.user_a = self.db.query(User).filter(User.id == self.user_a_id).first()
        self.user_b = self.db.query(User).filter(User.id == self.user_b_id).first()
        self.cat_groceries = self.db.query(Category).filter(Category.id == self.cat_groceries_id).first()
        self.cat_salary = self.db.query(Category).filter(Category.id == self.cat_salary_id).first()

    def tearDown(self):
        self.db.close()

    def test_01_create_transaction(self):
        """Test creating an income and an expense transaction."""
        req_income = TransactionCreate(
            amount=5000.00,
            type="income",
            date=date.today(),
            description="Monthly Software Engineer Salary",
            category_id=self.cat_salary.id,
            payment_method="Direct Deposit"
        )
        res_income = create_transaction(req_income, current_user=self.user_a, db=self.db)
        self.assertEqual(res_income["amount"], 5000.00)
        self.assertEqual(res_income["type"], "income")
        self.assertEqual(res_income["category_name"], "Salary")

        req_expense = TransactionCreate(
            amount=85.50,
            type="expense",
            date=date.today(),
            description="Whole Foods Groceries",
            category_id=self.cat_groceries.id,
            payment_method="Credit Card"
        )
        res_expense = create_transaction(req_expense, current_user=self.user_a, db=self.db)
        self.assertEqual(res_expense["amount"], 85.50)
        self.assertEqual(res_expense["type"], "expense")

    def test_02_list_and_filter_transactions(self):
        """Test listing transactions with category, type, and keyword filtering."""
        # Unfiltered list
        res_all = list_transactions(current_user=self.user_a, db=self.db)
        self.assertGreaterEqual(res_all["total"], 2)

        # Filter by type: expense
        res_expenses = list_transactions(type="expense", current_user=self.user_a, db=self.db)
        for item in res_expenses["items"]:
            self.assertEqual(item["type"], "expense")

        # Search by description
        res_search = list_transactions(search="Whole Foods", current_user=self.user_a, db=self.db)
        self.assertEqual(len(res_search["items"]), 1)
        self.assertIn("Whole Foods", res_search["items"][0]["description"])

    def test_03_update_transaction(self):
        """Test updating an existing transaction's amount and description."""
        tx = Transaction(
            user_id=self.user_a.id,
            category_id=self.cat_groceries.id,
            type="expense",
            amount=45.00,
            date=date.today(),
            description="Quick Snack"
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)

        update_req = TransactionUpdate(
            amount=65.25,
            description="Snacks & Drinks"
        )
        updated = update_transaction(tx.id, update_req, current_user=self.user_a, db=self.db)
        self.assertEqual(updated["amount"], 65.25)
        self.assertEqual(updated["description"], "Snacks & Drinks")

    def test_04_delete_transaction(self):
        """Test deleting a transaction."""
        tx = Transaction(
            user_id=self.user_a.id,
            category_id=self.cat_groceries.id,
            type="expense",
            amount=12.00,
            date=date.today(),
            description="To be deleted"
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(tx)

        del_res = delete_transaction(tx.id, current_user=self.user_a, db=self.db)
        self.assertEqual(del_res["id"], tx.id)

        with self.assertRaises(HTTPException) as ctx:
            get_transaction(tx.id, current_user=self.user_a, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_05_user_isolation(self):
        """Verify User B cannot access, modify, or delete User A's transaction."""
        tx_a = Transaction(
            user_id=self.user_a.id,
            category_id=self.cat_groceries.id,
            type="expense",
            amount=120.00,
            date=date.today(),
            description="Private Expense"
        )
        self.db.add(tx_a)
        self.db.commit()
        self.db.refresh(tx_a)

        # User B tries to view it
        with self.assertRaises(HTTPException) as ctx:
            get_transaction(tx_a.id, current_user=self.user_b, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

        # User B tries to update it
        with self.assertRaises(HTTPException) as ctx:
            update_transaction(tx_a.id, TransactionUpdate(amount=1.0), current_user=self.user_b, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

        # User B tries to delete it
        with self.assertRaises(HTTPException) as ctx:
            delete_transaction(tx_a.id, current_user=self.user_b, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

        # User B's list should not include User A's transaction
        res_b = list_transactions(current_user=self.user_b, db=self.db)
        self.assertEqual(res_b["total"], 0)

    def test_06_csv_sniffer_parsing(self):
        """Test multi-format CSV statement sniffer with currency signs and auto-categorization."""
        sample_csv = """
Date,Description,Amount,Category
2026-10-01,Tech Corp Monthly Salary,$6500.00,Salary
2026-10-03,Starbucks Downtown Coffee,-$6.75,Food & Dining
2026-10-05,Trader Joe Groceries,-$145.20,Groceries
2026-10-08,Uber Ride to Airport,-$38.50,
2026-10-10,Netflix Monthly Subscription,-$19.99,
"""
        transactions, errors = parse_csv_statement(
            csv_content=sample_csv,
            user_id=self.user_a.id,
            db=self.db
        )

        self.assertEqual(len(transactions), 5)
        self.assertEqual(len(errors), 0)

        # Verify Salary parsed as income
        self.assertEqual(transactions[0].type, "income")
        self.assertEqual(transactions[0].amount, 6500.00)

        # Verify negative amounts converted to positive expense
        self.assertEqual(transactions[1].type, "expense")
        self.assertEqual(transactions[1].amount, 6.75)

        # Verify auto-categorization
        self.assertIsNotNone(transactions[3].category_id)

if __name__ == "__main__":
    unittest.main()
