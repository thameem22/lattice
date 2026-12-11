from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class MutexLease(Base):
    """Named mutex. At most one live holder."""

    __tablename__ = "mutex_lease"
    __table_args__ = (UniqueConstraint("name", name="uq_mutex_name"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    holder_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    holder_activity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    holder_worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    fence_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
