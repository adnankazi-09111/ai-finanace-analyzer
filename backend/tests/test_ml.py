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
from finance_app.services.ml_engine import (
    predict_next_month_expenses,
    detect_spending_anomalies,
    cluster_spending_behavior
)

TEST_DB_FILE = BACKEND_DIR / "test_ml.db"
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

class TestMachineLearningModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        cls.user = User(
            email="ml_tester@finance.com",
            full_name="ML Research User",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        db.add(cls.user)
        db.commit()
        cls.user_id = cls.user.id

        # Seed categories
        cls.cat_dining = Category(user_id=cls.user_id, name="Food & Dining", type="expense", color="#F59E0B")
        cls.cat_rent = Category(user_id=cls.user_id, name="Housing & Rent", type="expense", color="#EF4444")
        cls.cat_groceries = Category(user_id=cls.user_id, name="Groceries", type="expense", color="#10B981")
        db.add_all([cls.cat_dining, cls.cat_rent, cls.cat_groceries])
        db.commit()

        # Seed 3 distinct months of expenses for time-series regression
        tx_data = [
            # Month 1 (2026-07): Total $1500
            (1000.0, date(2026, 7, 1), "Rent July", cls.cat_rent.id),
            (300.0, date(2026, 7, 10), "Groceries July", cls.cat_groceries.id),
            (200.0, date(2026, 7, 20), "Dining July", cls.cat_dining.id),
            # Month 2 (2026-08): Total $1600
            (1000.0, date(2026, 8, 1), "Rent August", cls.cat_rent.id),
            (350.0, date(2026, 8, 12), "Groceries August", cls.cat_groceries.id),
            (250.0, date(2026, 8, 22), "Dining August", cls.cat_dining.id),
            # Month 3 (2026-09): Total $1700
            (1000.0, date(2026, 9, 1), "Rent September", cls.cat_rent.id),
            (400.0, date(2026, 9, 15), "Groceries September", cls.cat_groceries.id),
            (300.0, date(2026, 9, 25), "Dining September", cls.cat_dining.id),
            # Normal dining micro-expenses for anomaly testing
            (18.50, date(2026, 9, 2), "Cafe Coffee", cls.cat_dining.id),
            (22.00, date(2026, 9, 5), "Lunch Wrap", cls.cat_dining.id),
            (19.00, date(2026, 9, 8), "Quick Lunch", cls.cat_dining.id),
            (25.00, date(2026, 9, 14), "Dinner Burger", cls.cat_dining.id),
            # CRITICAL OUTLIER: $950.00 luxury dining charge
            (950.00, date(2026, 9, 28), "Luxury Steakhouse Outlier", cls.cat_dining.id)
        ]

        for amt, dt, desc, cat_id in tx_data:
            db.add(Transaction(
                user_id=cls.user_id,
                category_id=cat_id,
                type="expense",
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

    def tearDown(self):
        self.db.close()

    def test_01_expense_prediction_pipeline(self):
        """Test walk-forward MAE model comparison, one-off spike exclusion, and calibrated low confidence on 3 months."""
        res = predict_next_month_expenses(user_id=self.user_id, db=self.db)

        # Should produce a realistic recurring baseline forecast (without $950 outlier explosion)
        self.assertGreater(res.predicted_next_month_expense, 1000.0)
        self.assertLess(res.predicted_next_month_expense, 2200.0)
        # With only 3 months of history, confidence MUST be flagged as 'low'
        self.assertEqual(res.confidence_level, "low")
        self.assertLessEqual(res.confidence_score, 0.45)
        self.assertIn("low confidence", res.confidence_note.lower())
        # Model comparison must evaluate Ridge, Same as Last Month, and 3-Month Average via MAE
        self.assertEqual(len(res.model_comparison), 3)
        compared_names = {m.model_name for m in res.model_comparison}
        self.assertIn("Scikit-Learn Ridge", compared_names)
        self.assertIn("Same as Last Month", compared_names)
        self.assertIn("3-Month Average", compared_names)
        self.assertIn("Ridge", res.model_used)

        # Verify category level forecasts and historical backtesting are generated
        self.assertGreater(len(res.category_forecasts), 0)
        self.assertGreaterEqual(len(res.actual_vs_predicted), 3)
        self.assertIn(res.trend_direction, ["increasing", "decreasing", "stable"])

    def test_02_isolation_forest_anomaly_detection(self):
        """Test Isolation Forest flags true outliers with high score and skips low-value/recurring noise."""
        # Add recurring Spotify payments that must NOT be falsely flagged
        sub_cat = Category(user_id=self.user_id, name="Subscriptions", type="expense", color="#F97316")
        self.db.add(sub_cat)
        self.db.commit()
        for dt, amt in [(date(2026, 7, 27), 14.99), (date(2026, 8, 27), 14.99), (date(2026, 9, 27), 16.99)]:
            self.db.add(Transaction(
                user_id=self.user_id, category_id=sub_cat.id, type="expense",
                amount=amt, date=dt, description="Spotify Duo Premium Plan",
            ))
        self.db.commit()

        res = detect_spending_anomalies(user_id=self.user_id, db=self.db)

        self.assertGreater(res.total_anomalies_detected, 0)
        outlier_descriptions = [a.description for a in res.anomalies]
        self.assertIn("Luxury Steakhouse Outlier", outlier_descriptions)
        self.assertNotIn("Spotify Duo Premium Plan", outlier_descriptions)

        # Inspect the flagged outlier & materiality threshold
        outlier_item = next(a for a in res.anomalies if a.description == "Luxury Steakhouse Outlier")
        self.assertEqual(outlier_item.amount, 950.00)
        self.assertEqual(outlier_item.category_name, "Food & Dining")
        self.assertGreaterEqual(outlier_item.anomaly_score, 0.35)
        self.assertIn("higher than your", outlier_item.reason.lower())
        self.assertEqual(outlier_item.severity, "high")

    def test_03_kmeans_behavioral_clustering(self):
        """Test K-Means clusters spending habits and assigns strictly unique persona names."""
        res = cluster_spending_behavior(user_id=self.user_id, db=self.db)

        self.assertGreaterEqual(res.total_clusters, 2)
        self.assertIsNotNone(res.dominant_cluster)
        self.assertIsNotNone(res.summary_insight)

        cluster_names = [c.name for c in res.clusters]
        self.assertEqual(len(cluster_names), len(set(cluster_names)), "Cluster persona names must be unique")

        for cluster in res.clusters:
            self.assertGreater(cluster.transaction_count, 0)
            self.assertGreater(cluster.total_spent, 0.0)
            self.assertGreater(len(cluster.key_characteristics), 0)

if __name__ == "__main__":
    unittest.main()
