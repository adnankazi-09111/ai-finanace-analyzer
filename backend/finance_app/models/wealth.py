from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from finance_app.database import Base


class AccountItem(Base):
    __tablename__ = "account_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    kind = Column(String(20), nullable=False)  # 'asset' or 'debt'
    category = Column(String(50), default="Cash", nullable=False)
    balance = Column(Float, nullable=False)
    apr = Column(Float, default=0.0, nullable=False)
    min_payment = Column(Float, default=0.0, nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="account_items")
