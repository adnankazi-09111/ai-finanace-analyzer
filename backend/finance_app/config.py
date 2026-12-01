import os
from pathlib import Path
from typing import List, Optional
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_INSECURE_DEFAULT_KEYS = {
    "",
    "finance-analyzer-super-secret-production-key-change-in-env-2026",
    "generate-a-strong-random-secret-key-for-production",
    "replace-with-a-random-48-char-production-secret-key",
    "production-finance-analyzer-secret-key-change-in-env",
    "changeme",
    "secret",
}


def _parse_bool(val: Optional[str], default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: Optional[str]) -> List[str]:
    if not raw:
        return ["http://localhost:8000", "http://127.0.0.1:8000"]
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    return origins or ["http://localhost:8000", "http://127.0.0.1:8000"]


def build_settings_from_env() -> "Settings":
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    is_prod = env == "production"
    secret = os.getenv(
        "SECRET_KEY",
        "" if is_prod else "finance-analyzer-local-dev-secret-key-do-not-use-in-prod-2026",
    )

    if is_prod and (secret in _INSECURE_DEFAULT_KEYS or len(secret) < 32):
        raise RuntimeError(
            "Production startup blocked: set a strong random SECRET_KEY (>= 32 chars) in environment variables."
        )

    cookie_secure_default = is_prod
    return Settings(
        ENVIRONMENT=env,
        IS_PRODUCTION=is_prod,
        SECRET_KEY=secret or "finance-analyzer-local-dev-secret-key-do-not-use-in-prod-2026",
        DATABASE_URL=os.getenv(
            "DATABASE_URL",
            f"sqlite:///{(BASE_DIR / 'finance.db').as_posix()}",
        ),
        CORS_ORIGINS=_parse_origins(os.getenv("CORS_ORIGINS")),
        COOKIE_SECURE=_parse_bool(os.getenv("COOKIE_SECURE"), default=cookie_secure_default),
        TRUST_PROXY_HEADERS=_parse_bool(os.getenv("TRUST_PROXY_HEADERS"), default=is_prod),
        RATE_LIMIT_ENABLED=_parse_bool(os.getenv("RATE_LIMIT_ENABLED"), default=True),
        LIVE_FX_ENABLED=_parse_bool(os.getenv("LIVE_FX_ENABLED"), default=True),
        MAX_UPLOAD_MB=max(1, int(os.getenv("MAX_UPLOAD_MB", "10"))),
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY") or None,
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        OPENAI_API_KEY=os.getenv("OPENAI_API_KEY") or None,
        OPENAI_MODEL=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        SMTP_HOST=os.getenv("SMTP_HOST") or None,
        SMTP_PORT=int(os.getenv("SMTP_PORT", "587")),
        SMTP_USER=os.getenv("SMTP_USER") or None,
        SMTP_PASSWORD=os.getenv("SMTP_PASSWORD") or None,
        SMTP_FROM=os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or None,
    )


class Settings(BaseModel):
    APP_NAME: str = "AI-Powered Personal Finance Analyzer"
    APP_VERSION: str = "2.0.0"
    API_PREFIX: str = "/api"
    ENVIRONMENT: str = "development"
    IS_PRODUCTION: bool = False

    # Security & Tokens
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    COOKIE_SECURE: bool = False
    TRUST_PROXY_HEADERS: bool = False
    RATE_LIMIT_ENABLED: bool = True

    # Database (SQLite locally, PostgreSQL in Docker/Cloud)
    DATABASE_URL: str

    # File Upload Guardrails
    MAX_UPLOAD_MB: int = 10

    # AI Integration (Gemini / OpenAI with deterministic fallback)
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Live Market FX
    LIVE_FX_ENABLED: bool = True

    # Email Delivery for Password Reset Verification
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM: Optional[str] = None

    # CORS
    CORS_ORIGINS: List[str]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


settings = build_settings_from_env()
