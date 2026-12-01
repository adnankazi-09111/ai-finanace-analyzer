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
from finance_app.services.analytics_engine import (
    get_dashboard_summary,
    get_category_breakdown,
    get_monthly_cashflow,
    get_daily_trend
)

TEST_DB_FILE = BACKEND_DIR / "test_analytics.db"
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

class TestAnalyticsModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        cls.user = User(
            email="warren@berkshire.com",
            full_name="Warren Investor",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        db.add(cls.user)
        db.commit()
        cls.user_id = cls.user.id

        # Seed categories
        cls.cat_rent = Category(user_id=cls.user_id, name="Rent & Housing", type="expense", color="#EF4444")
        cls.cat_groceries = Category(user_id=cls.user_id, name="Groceries", type="expense", color="#10B981")
        cls.cat_salary = Category(user_id=cls.user_id, name="Salary", type="income", color="#3B82F6")
        db.add_all([cls.cat_rent, cls.cat_groceries, cls.cat_salary])
        db.commit()

        # Seed 2 months of deterministic transactions
        # Previous Month (2026-09)
        t1 = Transaction(user_id=cls.user_id, category_id=cls.cat_salary.id, type="income", amount=5000.0, date=date(2026, 9, 1), description="Sep Salary")
        t2 = Transaction(user_id=cls.user_id, category_id=cls.cat_rent.id, type="expense", amount=1000.0, date=date(2026, 9, 2), description="Sep Rent")
        
        # Current Month (2026-10)
        t3 = Transaction(user_id=cls.user_id, category_id=cls.cat_salary.id, type="income", amount=6000.0, date=date(2026, 10, 1), description="Oct Salary + Bonus")
        t4 = Transaction(user_id=cls.user_id, category_id=cls.cat_rent.id, type="expense", amount=1200.0, date=date(2026, 10, 2), description="Oct Rent")
        t5 = Transaction(user_id=cls.user_id, category_id=cls.cat_groceries.id, type="expense", amount=300.0, date=date(2026, 10, 15), description="Oct Groceries")

        db.add_all([t1, t2, t3, t4, t5])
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

    def test_01_dashboard_summary_kpis(self):
        """Verify mathematical accuracy of totals, net savings, and savings rate."""
        summary = get_dashboard_summary(self.user, self.db)

        # Total Income: 5000 (Sep) + 6000 (Oct) = 11000
        self.assertEqual(summary.total_income, 11000.00)
        # Total Expenses: 1000 (Sep) + 1200 + 300 (Oct) = 2500
        self.assertEqual(summary.total_expenses, 2500.00)
        # Net Savings: 11000 - 2500 = 8500
        self.assertEqual(summary.net_savings, 8500.00)
        # Savings Rate: 8500 / 11000 * 100 = 77.27%
        self.assertAlmostEqual(summary.savings_rate_percentage, 77.27, places=2)
        # Transaction count
        self.assertEqual(summary.transaction_count, 5)

    def test_02_month_over_month_deltas(self):
        """Verify MoM percentage calculation comparing reference month to prior month."""
        summary = get_dashboard_summary(self.user, self.db)

        # Oct Income = 6000, Sep Income = 5000 -> +20.0%
        self.assertIsNotNone(summary.mom_income_change_pct)
        self.assertEqual(summary.mom_income_change_pct, 20.00)

        # Oct Expense = 1500 (1200+300), Sep Expense = 1000 -> +50.0%
        self.assertIsNotNone(summary.mom_expense_change_pct)
        self.assertEqual(summary.mom_expense_change_pct, 50.00)

    def test_03_category_breakdown_percentages(self):
        """Verify category breakdown calculates proportional percentages summing to 100%."""
        breakdown = get_category_breakdown(self.user_id, self.db)
        
        self.assertEqual(len(breakdown), 2)
        # Rent: 2200 / 2500 = 88.0%
        self.assertEqual(breakdown[0].category_name, "Rent & Housing")
        self.assertEqual(breakdown[0].total_amount, 2200.00)
        self.assertEqual(breakdown[0].percentage_of_total, 88.00)

        # Groceries: 300 / 2500 = 12.0%
        self.assertEqual(breakdown[1].category_name, "Groceries")
        self.assertEqual(breakdown[1].total_amount, 300.00)
        self.assertEqual(breakdown[1].percentage_of_total, 12.00)

        total_pct = sum(item.percentage_of_total for item in breakdown)
        self.assertEqual(round(total_pct), 100)

    def test_04_monthly_cashflow_timeline(self):
        """Verify chronological monthly income vs expense buckets."""
        cashflow = get_monthly_cashflow(self.user_id, self.db)
        self.assertEqual(len(cashflow), 2)

        # Sep 2026
        self.assertEqual(cashflow[0].month_year, "2026-09")
        self.assertEqual(cashflow[0].total_income, 5000.00)
        self.assertEqual(cashflow[0].total_expense, 1000.00)
        self.assertEqual(cashflow[0].net_savings, 4000.00)

        # Oct 2026
        self.assertEqual(cashflow[1].month_year, "2026-10")
        self.assertEqual(cashflow[1].total_income, 6000.00)
        self.assertEqual(cashflow[1].total_expense, 1500.00)
        self.assertEqual(cashflow[1].net_savings, 4500.00)

    def test_05_pdf_report_generation(self):
        """Verify pure-Python PDF generation produces valid PDF 1.4 binary stream."""
        from finance_app.services.analytics_engine import generate_financial_pdf_report
        pdf_stream = generate_financial_pdf_report(self.user, self.db)
        data = pdf_stream.getvalue()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.endswith(b"%%EOF"))
        self.assertGreater(len(data), 500)

if __name__ == "__main__":
    unittest.main()
