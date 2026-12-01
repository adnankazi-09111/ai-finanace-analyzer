import os
import sys
import unittest
from pathlib import Path

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from finance_app.database import Base
from finance_app.auth.security import hash_password, verify_password, create_access_token, decode_access_token
from finance_app.auth.dependencies import get_current_user
from finance_app.models.user import User
from finance_app.models.category import Category
from finance_app.schemas.auth import UserRegister, UserLogin
from finance_app.routers.auth import register, login, get_profile, reset_password, PasswordResetRequest

# Dedicated SQLite test database
TEST_DB_FILE = BACKEND_DIR / "test_finance.db"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_FILE.as_posix()}"

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

class TestAuthModule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.drop_all(bind=test_engine)
        Base.metadata.create_all(bind=test_engine)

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

    def test_01_password_hashing(self):
        """Test that Argon2 correctly hashes and verifies passwords."""
        plain = "MySecurePassword2026!"
        hashed = hash_password(plain)
        
        self.assertNotEqual(plain, hashed)
        self.assertTrue(verify_password(plain, hashed))
        self.assertFalse(verify_password("WrongPassword123", hashed))

    def test_02_jwt_token_lifecycle(self):
        """Test JWT token creation, decoding, tampering, and expiration."""
        payload = {"sub": "analyst@finance.com", "user_id": 99}
        token = create_access_token(payload, expires_delta_seconds=60)
        
        decoded = decode_access_token(token)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded["sub"], "analyst@finance.com")
        self.assertEqual(decoded["user_id"], 99)

        # Test tampered token signature failure
        tampered = token[:-4] + "abcd"
        self.assertIsNone(decode_access_token(tampered))

        # Test expired token
        expired_token = create_access_token(payload, expires_delta_seconds=-10)
        self.assertIsNone(decode_access_token(expired_token))

    def test_03_user_registration(self):
        """Test registration creates user and seeds default categories."""
        req = UserRegister(
            email="sarah.connor@example.com",
            full_name="Sarah Connor",
            password="ResistancePassword2026",
            currency="USD"
        )
        response = register(req, db=self.db)
        
        self.assertIn("access_token", response)
        self.assertEqual(response["user"].email, "sarah.connor@example.com")
        self.assertEqual(response["user"].full_name, "Sarah Connor")

        # Verify user exists in database
        saved_user = self.db.query(User).filter(User.email == "sarah.connor@example.com").first()
        self.assertIsNotNone(saved_user)
        self.assertTrue(verify_password("ResistancePassword2026", saved_user.hashed_password))

        # Verify default categories were seeded
        user_cats = self.db.query(Category).filter(Category.user_id == saved_user.id).all()
        self.assertGreater(len(user_cats), 5, "User should have default categories seeded.")

    def test_04_duplicate_registration_rejected(self):
        """Test registering with an existing email raises HTTP 400 Bad Request."""
        req = UserRegister(
            email="sarah.connor@example.com",
            full_name="Sarah Duplicate",
            password="AnotherPassword",
            currency="USD"
        )
        with self.assertRaises(HTTPException) as ctx:
            register(req, db=self.db)
            
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("already exists", ctx.exception.detail)

    def test_05_user_login(self):
        """Test user login returns token on valid credentials, raises 401 on invalid."""
        # Valid credentials
        success_req = UserLogin(
            email="sarah.connor@example.com",
            password="ResistancePassword2026"
        )
        login_res = login(success_req, db=self.db)
        self.assertIn("access_token", login_res)

        # Invalid password
        bad_req = UserLogin(
            email="sarah.connor@example.com",
            password="WrongPassword"
        )
        with self.assertRaises(HTTPException) as ctx:
            login(bad_req, db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_06_get_current_user_dependency(self):
        """Test get_current_user dependency injection with valid and invalid tokens."""
        user = self.db.query(User).filter(User.email == "sarah.connor@example.com").first()
        token = create_access_token(data={"sub": user.email, "user_id": user.id})

        # Valid credentials
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        authenticated_user = get_current_user(credentials=creds, db=self.db)
        self.assertEqual(authenticated_user.email, user.email)

        # Profile retrieval
        profile = get_profile(current_user=authenticated_user)
        self.assertEqual(profile.email, user.email)

        # Invalid credentials
        bad_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid.token.here")
        with self.assertRaises(HTTPException) as ctx:
            get_current_user(credentials=bad_creds, db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_07_password_reset_flow(self):
        """Test recovering an existing account via password reset."""
        reset_res = reset_password(
            PasswordResetRequest(email="sarah.connor@example.com", new_password="NewPassword2026!"),
            db=self.db,
        )
        self.assertIn("access_token", reset_res)

        login_res = login(
            UserLogin(email="sarah.connor@example.com", password="NewPassword2026!"),
            db=self.db,
        )
        self.assertIn("access_token", login_res)

        with self.assertRaises(HTTPException) as ctx:
            reset_password(
                PasswordResetRequest(email="missing@example.com", new_password="Password123"),
                db=self.db,
            )
        self.assertEqual(ctx.exception.status_code, 404)

if __name__ == "__main__":
    unittest.main()
