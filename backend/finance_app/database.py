from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from finance_app.config import settings

# Engine configuration (SQLite requires check_same_thread=False)
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False
)

Base = declarative_base()

def get_db():
    """Dependency that yields a database session and ensures it closes properly."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
