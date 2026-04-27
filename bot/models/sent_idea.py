from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class SentIdea(Base):
    __tablename__ = "sent_ideas"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE")
    )
    idea_text: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="sent_ideas")
