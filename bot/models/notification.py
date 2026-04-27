from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class NotificationSettings(Base):
    __tablename__ = "notification_settings"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE"), unique=True
    )
    frequency_days: Mapped[float] = mapped_column(Float)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    smart_mode: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="notification_settings")
