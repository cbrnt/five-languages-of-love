from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class CustomIdea(Base):
    __tablename__ = "custom_ideas"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE")
    )
    text: Mapped[str] = mapped_column(Text)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="custom_ideas")
