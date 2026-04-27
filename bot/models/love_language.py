import enum
from sqlalchemy import Boolean, Enum, ForeignKey, SmallInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class LoveLanguage(str, enum.Enum):
    words_of_affirmation = "words_of_affirmation"
    acts_of_service = "acts_of_service"
    receiving_gifts = "receiving_gifts"
    quality_time = "quality_time"
    physical_touch = "physical_touch"

LANGUAGE_NAMES = {
    LoveLanguage.words_of_affirmation: "💬 Слова признания",
    LoveLanguage.acts_of_service: "🤝 Помощь и забота",
    LoveLanguage.receiving_gifts: "🎁 Подарки",
    LoveLanguage.quality_time: "⏱ Качественное время",
    LoveLanguage.physical_touch: "🤗 Прикосновения",
}

class PersonLoveLanguage(Base):
    __tablename__ = "person_love_languages"
    __table_args__ = (UniqueConstraint("person_id", "love_language"),)

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    love_language: Mapped[LoveLanguage] = mapped_column(Enum(LoveLanguage))
    priority: Mapped[int] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    person: Mapped["Person"] = relationship(back_populates="love_languages")
    notification_settings: Mapped["NotificationSettings"] = relationship(
        back_populates="person_love_language", cascade="all, delete-orphan", uselist=False
    )
    sent_ideas: Mapped[list["SentIdea"]] = relationship(back_populates="person_love_language", cascade="all, delete-orphan")
    custom_ideas: Mapped[list["CustomIdea"]] = relationship(back_populates="person_love_language", cascade="all, delete-orphan")
