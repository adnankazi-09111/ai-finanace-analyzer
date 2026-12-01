import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.database import Base
from finance_app.models.user import User
from finance_app.models.goal import Goal
from finance_app.models.transaction import Transaction
from finance_app.auth.security import hash_password
from finance_app.schemas.goal import GoalCreate, GoalUpdate
from finance_app.routers.goals import (
    list_goals,
    create_goal,
    update_goal,
    delete_goal
)

TEST_DB_FILE = BACKEND_DIR / "test_goals.db"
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

class TestGoalsModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

        db = TestingSessionLocal()
        cls.user = User(
            email="goaltester@finance.com",
            full_name="Goal Tester",
            hashed_password=hash_password("password123"),
            currency="USD"
        )
        db.add(cls.user)
        db.commit()
        cls.user_id = cls.user.id

        # Seed income and expense for positive velocity
        db.add_all([
            Transaction(user_id=cls.user_id, type="income", amount=5000.0, date=date.today(), description="Salary"),
            Transaction(user_id=cls.user_id, type="expense", amount=2000.0, date=date.today(), description="Expenses")
        ])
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

    def test_01_create_goal(self):
        """Test creating a financial savings target."""
        req = GoalCreate(
            title="Emergency Fund",
            target_amount=10000.0,
            current_amount=2500.0,
            target_date=date.today() + timedelta(days=180),
            category="Emergency Fund"
        )
        res = create_goal(req, current_user=self.user, db=self.db)
        self.assertEqual(res["title"], "Emergency Fund")
        self.assertEqual(res["target_amount"], 10000.0)
        self.assertEqual(res["current_amount"], 2500.0)
        self.assertEqual(res["progress_percentage"], 25.0)
        self.assertIsNotNone(res["projected_completion_date"])

    def test_02_list_goals_and_velocity(self):
        """Test listing goals with ETA calculations."""
        goals = list_goals(current_user=self.user, db=self.db)
        self.assertGreaterEqual(len(goals), 1)
        self.assertIn(goals[0]["on_track_status"], ["ahead", "on_track", "behind"])

    def test_03_update_goal(self):
        """Test adding funds to an existing goal."""
        goals = list_goals(current_user=self.user, db=self.db)
        goal_id = goals[0]["id"]

        update_req = GoalUpdate(current_amount=5000.0)
        res = update_goal(goal_id, update_req, current_user=self.user, db=self.db)
        self.assertEqual(res["current_amount"], 5000.0)
        self.assertEqual(res["progress_percentage"], 50.0)

    def test_04_delete_goal(self):
        """Test deleting a goal."""
        goals = list_goals(current_user=self.user, db=self.db)
        goal_id = goals[0]["id"]

        del_res = delete_goal(goal_id, current_user=self.user, db=self.db)
        self.assertEqual(del_res["id"], goal_id)

if __name__ == "__main__":
    unittest.main()
