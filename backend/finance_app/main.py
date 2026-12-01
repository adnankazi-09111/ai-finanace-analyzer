from pathlib import Path
from sqlalchemy import text
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from finance_app.config import settings
from finance_app.database import engine, Base
import finance_app.models  # Ensures all SQLAlchemy models are registered
from finance_app.routers import auth, transactions, analytics, ml, chat, goals, budgets, subscriptions, wealth
from finance_app.services.rate_limiter import rate_limiter


def _ensure_sqlite_migrations():
    """Safely adds new columns to existing SQLite tables without dropping user data."""
    if not settings.DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(transactions)")).fetchall()}
        if cols and "is_tax_deductible" not in cols:
            conn.execute(text("ALTER TABLE transactions ADD COLUMN is_tax_deductible BOOLEAN NOT NULL DEFAULT 0"))


# Initialize Database Schema & Migrate
Base.metadata.create_all(bind=engine)
_ensure_sqlite_migrations()

# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Production-grade AI-powered Personal Finance Intelligence Platform",
    docs_url=None if settings.IS_PRODUCTION else "/docs",
    redoc_url=None if settings.IS_PRODUCTION else "/redoc",
)

# CORS Middleware (strict origin allow-list; never wildcard with credentials)
allow_creds = "*" not in settings.CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=allow_creds,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def _get_client_ip(request: Request) -> str:
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    path = request.url.path

    # Sliding-window rate limiting on public API endpoints
    if settings.RATE_LIMIT_ENABLED and path.startswith(settings.API_PREFIX) and path != "/api/health":
        ip = _get_client_ip(request)
        if path.startswith("/api/auth/"):
            bucket, limit = "auth", 20
        elif path in {"/api/chat", "/api/transactions/upload-csv", "/api/transactions/scan-receipt"}:
            bucket, limit = "ai_upload", 30
        else:
            bucket, limit = "api_general", 180

        allowed, remaining, retry_after = rate_limiter.check(bucket, ip, limit=limit, window_seconds=60)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Rate limit exceeded. Please retry in {retry_after} seconds."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
    else:
        response = await call_next(request)

    # Hardened browser security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    if settings.IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    if path.startswith("/static/") or path in {
        "/", "/index.html", "/index.htm", "/login", "/login.html", "/login.htm", "/showcase", "/showcase.html"
    }:
        response.headers["Cache-Control"] = "no-cache, must-revalidate"

    return response


# Include API Routers
app.include_router(auth.router, prefix=settings.API_PREFIX)
app.include_router(transactions.router, prefix=settings.API_PREFIX)
app.include_router(analytics.router, prefix=settings.API_PREFIX)
app.include_router(ml.router, prefix=settings.API_PREFIX)
app.include_router(chat.router, prefix=settings.API_PREFIX)
app.include_router(goals.router, prefix=settings.API_PREFIX)
app.include_router(budgets.router, prefix=settings.API_PREFIX)
app.include_router(subscriptions.router, prefix=settings.API_PREFIX)
app.include_router(wealth.router, prefix=settings.API_PREFIX)


@app.get("/api/health", tags=["System"])
def health_check():
    """System health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


# Frontend Static and HTML Route Handlers
FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    @app.get("/index.htm", include_in_schema=False)
    def serve_frontend_index():
        index_file = FRONTEND_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"message": "Welcome to AI Finance Analyzer API. Visit /docs for Swagger UI."}

    @app.get("/login", include_in_schema=False)
    @app.get("/login.html", include_in_schema=False)
    @app.get("/login.htm", include_in_schema=False)
    @app.get("/showcase", include_in_schema=False)
    @app.get("/showcase.html", include_in_schema=False)
    def serve_frontend_login():
        login_file = FRONTEND_DIR / "login.html"
        if login_file.exists():
            return FileResponse(str(login_file))
        return FileResponse(str(FRONTEND_DIR / "index.html"))
