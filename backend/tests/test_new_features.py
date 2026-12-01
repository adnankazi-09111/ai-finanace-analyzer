import asyncio
import io
import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi import UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import finance_app.models  # noqa: F401
from finance_app.database import Base
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.models.transaction import Transaction
from finance_app.auth.security import hash_password
from finance_app.routers.auth import CurrencyPreferenceRequest, update_user_currency, seed_user_categories
from finance_app.routers.budgets import BudgetUpsert, upsert_budget, get_budgets_dashboard, delete_budget
from finance_app.routers.subscriptions import (
    SubscriptionToggleRequest,
    CustomSubscriptionCreate,
    list_subscriptions_manager,
    toggle_subscription_status,
    add_custom_subscription,
)
from finance_app.routers.wealth import (
    AccountItemCreate,
    create_wealth_item,
    get_wealth_summary,
    delete_wealth_item,
)
from finance_app.routers.transactions import (
    import_csv_text,
    export_transactions_csv,
    create_transaction,
)
from finance_app.routers.analytics import fetch_tax_summary, export_tax_report_html
from finance_app.schemas.transaction import TransactionCreate
from finance_app.services.receipt_scanner import scan_receipt_bytes

TEST_DB_FILE = BACKEND_DIR / "test_new_features.db"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_FILE.as_posix()}"

test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, expire_on_commit=False)


class TestNewFeaturesModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        cls.user = User(
            email="protester@finance.com",
            full_name="Pro Tester",
            hashed_password=hash_password("password123"),
            currency="USD",
        )
        db.add(cls.user)
        db.commit()
        db.refresh(cls.user)
        seed_user_categories(db, cls.user.id)

        cats = db.query(Category).filter(Category.user_id == cls.user.id).all()
        cls.cat_by_name = {c.name: c for c in cats}
        cls.user_id = cls.user.id
        db.close()

    @classmethod
    def tearDownClass(cls):
        test_engine.dispose()
        if TEST_DB_FILE.exists():
            os.remove(TEST_DB_FILE)

    def setUp(self):
        self.db = TestingSessionLocal()
        self.user = self.db.query(User).filter(User.id == self.user_id).first()

    def tearDown(self):
        self.db.close()

    def test_01_budgets_and_burn_rate_alerts(self):
        """Test creating category budgets, tracking spend utilization, and burn-rate alerts."""
        groceries_id = self.cat_by_name["Groceries"].id
        dining_id = self.cat_by_name["Food & Dining"].id

        today = date.today()
        self.db.add_all([
            Transaction(user_id=self.user_id, category_id=groceries_id, type="expense", amount=420.0, date=today, description="Whole Foods Market"),
            Transaction(user_id=self.user_id, category_id=dining_id, type="expense", amount=120.0, date=today, description="Local Cafe"),
        ])
        self.db.commit()

        upsert_budget(BudgetUpsert(category_id=groceries_id, monthly_limit=500.0, alert_threshold=0.80), self.user, self.db)
        res = upsert_budget(BudgetUpsert(category_id=dining_id, monthly_limit=400.0, alert_threshold=0.80), self.user, self.db)

        self.assertEqual(res.total_budgeted, 900.0)
        self.assertEqual(res.total_spent_in_budgets, 540.0)
        groc = next(b for b in res.budgets if b.category_id == groceries_id)
        self.assertEqual(groc.utilization_pct, 84.0)
        self.assertIn(groc.alert_level, ("warning", "exceeded"))

        # Delete dining budget
        din = next(b for b in res.budgets if b.category_id == dining_id)
        delete_budget(din.id, self.user, self.db)
        after = get_budgets_dashboard(self.user, self.db)
        self.assertEqual(len(after.budgets), 1)

    def test_02_subscriptions_manager_price_hike_and_toggle(self):
        """Test recurring subscription detection, price hike alert, and Keep/Cancel savings toggle."""
        today = date.today()
        sub_cat = self.cat_by_name["Subscriptions"].id
        shop_cat = self.cat_by_name["Shopping & Gadgets"].id
        self.db.add_all([
            Transaction(user_id=self.user_id, category_id=sub_cat, type="expense", amount=15.99, date=today - timedelta(days=35), description="Netflix Ultra HD"),
            Transaction(user_id=self.user_id, category_id=sub_cat, type="expense", amount=22.99, date=today - timedelta(days=5), description="Netflix Ultra HD"),
            # One-off Apple Store hardware purchase MUST NOT be misclassified as a monthly subscription
            Transaction(user_id=self.user_id, category_id=shop_cat, type="expense", amount=4899.00, date=today - timedelta(days=12), description="Apple Store MacBook Studio Workstation"),
        ])
        self.db.commit()

        mgr = list_subscriptions_manager(self.user, self.db)
        self.assertGreaterEqual(mgr["active_count"], 1)
        merchants_low = [s["merchant"].lower() for s in mgr["subscriptions"]]
        self.assertFalse(any("macbook" in m for m in merchants_low), "One-off MacBook purchase must not appear as subscription")
        netflix = next(s for s in mgr["subscriptions"] if "netflix" in s["merchant"].lower())
        self.assertTrue(netflix["price_hike"])
        self.assertAlmostEqual(netflix["price_delta"], 7.0, places=2)

        toggled = toggle_subscription_status(
            SubscriptionToggleRequest(
                merchant_key=netflix["merchant_key"],
                display_name=netflix["merchant"],
                status="canceled_sim",
            ),
            self.user,
            self.db,
        )
        self.assertEqual(toggled["canceled_sim_count"], 1)
        self.assertAlmostEqual(toggled["simulated_annual_savings"], round(22.99 * 12, 2), places=2)

        custom = add_custom_subscription(
            CustomSubscriptionCreate(display_name="Adobe Cloud", amount=29.99, billing_day=15),
            self.user,
            self.db,
        )
        self.assertTrue(any(s["merchant"] == "Adobe Cloud" for s in custom["subscriptions"]))

    def test_03_wealth_net_worth_and_avalanche_vs_snowball(self):
        """Test asset/debt balances, net worth calculation, and Avalanche beating or matching Snowball interest."""
        create_wealth_item(AccountItemCreate(name="Brokerage", kind="asset", category="Investment", balance=25000.0), self.user, self.db)
        create_wealth_item(AccountItemCreate(name="High APR Card", kind="debt", category="Credit Card", balance=4000.0, apr=24.0, min_payment=120.0), self.user, self.db)
        create_wealth_item(AccountItemCreate(name="Small Auto Loan", kind="debt", category="Loan", balance=2000.0, apr=5.0, min_payment=100.0), self.user, self.db)

        summary = get_wealth_summary(extra_payment=300.0, current_user=self.user, db=self.db)
        self.assertEqual(summary.total_assets, 25000.0)
        self.assertEqual(summary.total_debt, 6000.0)
        self.assertEqual(summary.net_worth, 19000.0)
        self.assertLessEqual(summary.avalanche.total_interest_paid, summary.snowball.total_interest_paid)
        self.assertGreater(summary.avalanche.interest_saved_vs_minimum, 0.0)
        self.assertEqual(summary.avalanche.payoff_order[0], "High APR Card")
        self.assertEqual(summary.snowball.payoff_order[0], "Small Auto Loan")

        # Verify item deletion
        first_id = summary.items[0].id
        delete_wealth_item(first_id, self.user, self.db)
        after = get_wealth_summary(extra_payment=300.0, current_user=self.user, db=self.db)
        self.assertEqual(len(after.items), 2)

    def test_04_csv_duplicate_guard_and_csv_export(self):
        """Test duplicate protection during CSV import and clean CSV export output."""
        csv_body = (
            "Date,Description,Amount,Category\n"
            "2026-10-01,Test Salary Deposit,$4000.00,Salary\n"
            "2026-10-05,Unique Coffee Purchase,-$9.50,Food & Dining\n"
            "2026-10-05,Unique Coffee Purchase,-$9.50,Food & Dining\n"
        )

        res1 = import_csv_text(content_str=csv_body, allow_duplicates=False, user_id=self.user_id, db=self.db)
        self.assertEqual(res1["inserted_count"], 2)
        self.assertEqual(res1["duplicate_skipped_count"], 1)

        # Re-upload exact same file: all 3 rows should be caught as duplicates
        res2 = import_csv_text(content_str=csv_body, allow_duplicates=False, user_id=self.user_id, db=self.db)
        self.assertEqual(res2["inserted_count"], 0)
        self.assertEqual(res2["duplicate_skipped_count"], 3)

        # Export CSV
        resp = export_transactions_csv(current_user=self.user, db=self.db)
        self.assertEqual(resp.media_type, "text/csv")

    def test_05_receipt_scanner_extraction(self):
        """Test receipt parser extracts merchant, amount, date, and tax flag from text receipt."""
        receipt_txt = (
            b"CVS Pharmacy Health & Wellness\n"
            b"Date: 2026-11-12\n"
            b"Prescription Copay     $24.00\n"
            b"Vitamins               $18.50\n"
            b"TOTAL:                 $42.50\n"
        )
        parsed = scan_receipt_bytes(receipt_txt, "cvs_receipt.txt", self.user_id, self.db)
        self.assertEqual(parsed["merchant"], "CVS Pharmacy Health & Wellness")
        self.assertEqual(parsed["amount"], 42.50)
        self.assertEqual(parsed["date"], "2026-11-12")
        self.assertTrue(parsed["is_tax_deductible"])

    def test_06_tax_deductible_and_currency_conversion(self):
        """Test tax-deductible transaction tagging, tax summary dossier, and multi-currency conversion."""
        tx = create_transaction(
            TransactionCreate(
                amount=100.0,
                type="expense",
                date=date.today(),
                description="MacBook Business Charger",
                is_tax_deductible=True,
                input_currency="USD",
            ),
            self.user,
            self.db,
        )
        self.assertTrue(tx["is_tax_deductible"])

        tax = fetch_tax_summary(self.user, self.db)
        self.assertGreaterEqual(tax["deductible_count"], 1)
        self.assertGreater(tax["estimated_tax_shield_22pct"], 0.0)
        html_dossier = export_tax_report_html(self.user, self.db)
        self.assertIn("Tax Deduction", html_dossier)

        # Convert account currency USD -> INR
        updated_user = update_user_currency(
            CurrencyPreferenceRequest(currency="INR", convert_existing=True),
            self.user,
            self.db,
        )
        self.assertEqual(updated_user.currency, "INR")

    def test_07_new_frontend_modules_exist(self):
        """Verify new modular frontend scripts exist."""
        root = BACKEND_DIR.parent / "frontend" / "js"
        for fname in ("budgets.js", "subscriptions.js", "wealth.js"):
            self.assertTrue((root / fname).exists(), f"Missing {fname}")


if __name__ == "__main__":
    unittest.main()
