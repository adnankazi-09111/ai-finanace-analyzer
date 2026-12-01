import sys
import unittest
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.database import Base
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.auth.security import hash_password
from finance_app.services.ai_insights import (
    generate_financial_insights,
    process_chat_query
)

TEST_DB_FILE = BACKEND_DIR / "test_chat.db"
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

class TestChatAndInsightsModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        cls.user = User(
            email="chattester@finance.com",
            full_name="Alex Bot Tester",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        db.add(cls.user)
        db.commit()
        cls.user_id = cls.user.id

        # Seed categories
        cls.cat_dining = Category(user_id=cls.user_id, name="Food & Dining", type="expense", color="#F59E0B")
        cls.cat_rent = Category(user_id=cls.user_id, name="Housing & Rent", type="expense", color="#EF4444")
        cls.cat_salary = Category(user_id=cls.user_id, name="Salary", type="income", color="#10B981")
        db.add_all([cls.cat_dining, cls.cat_rent, cls.cat_salary])
        db.commit()

        # Seed realistic transactions:
        # Income: $6000
        # Housing: $1500
        # Dining: $500
        # Net savings: $4000 (Savings rate: 66.7%)
        tx_data = [
            (6000.0, date(2026, 10, 1), "Tech Salary", cls.cat_salary.id, "income"),
            (1500.0, date(2026, 10, 2), "Monthly Apartment Rent", cls.cat_rent.id, "expense"),
            (120.0, date(2026, 10, 5), "Dinner with Friends", cls.cat_dining.id, "expense"),
            (80.0, date(2026, 10, 12), "Weekend Brunch", cls.cat_dining.id, "expense"),
            (300.0, date(2026, 10, 20), "Family Celebration Dinner", cls.cat_dining.id, "expense")
        ]

        for amt, dt, desc, cat_id, t_type in tx_data:
            db.add(Transaction(
                user_id=cls.user_id,
                category_id=cat_id,
                type=t_type,
                amount=amt,
                date=dt,
                description=desc
            ))

        db.commit()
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
        self.user = self.db.query(User).filter(User.id == self.user_id).first()

    def tearDown(self):
        self.db.close()

    def test_01_generate_financial_insights(self):
        """Test financial health score, summary, and actionable recommendations."""
        res = generate_financial_insights(user=self.user, db=self.db)

        self.assertGreaterEqual(res.health_score, 50)
        self.assertIn(res.health_grade, ["A", "B", "C"])
        self.assertEqual(res.top_spending_category, "Housing & Rent")
        self.assertEqual(res.top_spending_amount, 1500.00)
        self.assertGreater(len(res.insights), 0)
        self.assertIn("financial health score", res.executive_summary.lower())

    def test_02_chatbot_top_spending_query(self):
        """Test chatbot answers 'Where am I spending the most?' with exact numbers."""
        res = process_chat_query(
            user=self.user,
            query_text="Where am I spending the most?",
            db=self.db
        )
        self.assertEqual(res.intent, "TOP_SPENDING")
        self.assertIn("Housing & Rent", res.reply)
        self.assertIn("1,500.00", res.reply)
        self.assertGreater(len(res.suggested_followups), 0)

    def test_03_chatbot_savings_query(self):
        """Test chatbot answers 'How much did I save this month?' with exact numbers."""
        res = process_chat_query(
            user=self.user,
            query_text="How much did I save this month?",
            db=self.db
        )
        self.assertEqual(res.intent, "SAVINGS")
        # Net savings: 6000 - 2000 = 4000
        self.assertIn("4,000.00", res.reply)
        self.assertIn("66.7%", res.reply)

    def test_04_chatbot_prediction_query(self):
        """Test chatbot answers 'Predict my next month's spending'."""
        res = process_chat_query(
            user=self.user,
            query_text="Predict my next month's spending",
            db=self.db
        )
        self.assertEqual(res.intent, "PREDICTION")
        self.assertIn("Forecast", res.reply)
        self.assertIn("Ridge", res.reply)

    def test_05_chatbot_reduce_expenses_query(self):
        """Test chatbot answers 'How can I reduce my monthly expenses?' with actual categories."""
        res = process_chat_query(
            user=self.user,
            query_text="How can I reduce my monthly expenses?",
            db=self.db
        )
        self.assertEqual(res.intent, "REDUCE_EXPENSES")
        self.assertIn("Food & Dining", res.reply)
        self.assertIn("50/30/20", res.reply)

    def test_06_chatbot_pdf_statement_query(self):
        """Test chatbot answers user requests for income and expense in PDF format."""
        queries = [
            "can we show expanse and income of indivual in pdf format if they ask",
            "show my expenses and income in pdf",
            "give me my pdf statement",
            "download statement in pdf format"
        ]
        for q in queries:
            res = process_chat_query(user=self.user, query_text=q, db=self.db)
            self.assertEqual(res.intent, "PDF_STATEMENT", f"Failed for query: {q}")
            self.assertIn("PDF Statement", res.reply)
            self.assertIn("/api/analytics/export/pdf", res.reply)
            self.assertIn("/api/analytics/report/html", res.reply)
            self.assertIn("Total Individual Income", res.reply)
            self.assertIn("Total Individual Expenses", res.reply)

if __name__ == "__main__":
    unittest.main()
