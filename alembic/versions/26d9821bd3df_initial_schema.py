"""initial schema

Revision ID: 26d9821bd3df
Revises:
Create Date: 2026-04-27 15:09:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '26d9821bd3df'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('telegram_id', sa.BigInteger(), nullable=False),
        sa.Column('timezone', sa.String(length=50), nullable=False, server_default='UTC'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.PrimaryKeyConstraint('telegram_id'),
    )

    op.create_table(
        'people',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.telegram_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'quiz_sessions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('target_name', sa.String(length=100), nullable=False),
        sa.Column('current_step', sa.SmallInteger(), nullable=False, server_default='0'),
        sa.Column('answers', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.telegram_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'person_love_languages',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('person_id', sa.String(), nullable=False),
        sa.Column('love_language', sa.Enum(
            'words_of_affirmation', 'acts_of_service', 'receiving_gifts',
            'quality_time', 'physical_touch', name='lovelanguage'
        ), nullable=False),
        sa.Column('priority', sa.SmallInteger(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.ForeignKeyConstraint(['person_id'], ['people.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('person_id', 'love_language'),
    )

    op.create_table(
        'notification_settings',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('person_love_language_id', sa.String(), nullable=False),
        sa.Column('frequency_days', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('last_sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_send_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('smart_mode', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.ForeignKeyConstraint(['person_love_language_id'], ['person_love_languages.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('person_love_language_id'),
    )
    op.create_index('ix_notification_settings_next_send_at', 'notification_settings', ['next_send_at', 'is_active'])

    op.create_table(
        'sent_ideas',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('person_love_language_id', sa.String(), nullable=False),
        sa.Column('idea_text', sa.Text(), nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['person_love_language_id'], ['person_love_languages.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )

    op.create_table(
        'custom_ideas',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('person_love_language_id', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=True),
        sa.Column('is_done', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['person_love_language_id'], ['person_love_languages.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_custom_ideas_scheduled_for', 'custom_ideas', ['scheduled_for', 'is_done'])


def downgrade() -> None:
    op.drop_index('ix_custom_ideas_scheduled_for', table_name='custom_ideas')
    op.drop_table('custom_ideas')
    op.drop_table('sent_ideas')
    op.drop_index('ix_notification_settings_next_send_at', table_name='notification_settings')
    op.drop_table('notification_settings')
    op.drop_table('person_love_languages')
    op.drop_table('quiz_sessions')
    op.drop_table('people')
    op.drop_table('users')
    op.execute("DROP TYPE IF EXISTS lovelanguage")
