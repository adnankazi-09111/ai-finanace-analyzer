from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from finance_app.database import Base


class SubscriptionStatus(Base):
    __tablename__ = "subscription_statuses"
    __table_args__ = (
        UniqueConstraint("user_id", "merchant_key", name="uq_sub_user_merchant"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    merchant_key = Column(String(120), nullable=False)
    display_name = Column(String(150), nullable=False)
    category_name = Column(String(80), default="Subscriptions", nullable=False)
    status = Column(String(30), default="active", nullable=False)  # 'active' or 'canceled_sim'
    custom_amount = Column(Float, nullable=True)
    billing_day = Column(Integer, default=1, nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="subscription_statuses")
