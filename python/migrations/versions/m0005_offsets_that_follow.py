"""
The two offsets of a row of `consumer_offsets` follow each other (ADR 60)

If there is already a row where they do not, this fails and changes nothing: somebody has to look at
it, since records may be missing.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from typing import Final

from alembic import op

revision: Final[str] = "0005"
down_revision: Final[str | None] = "0004"

OFFSETS_FOLLOW: Final[str] = """
ALTER TABLE consumer_offsets
    ADD CONSTRAINT consumer_offsets_follow CHECK (next_offset = last_record_offset + 1);

COMMENT ON CONSTRAINT consumer_offsets_follow ON consumer_offsets IS
    'The next offset is the one right after the last record. With a gap between them, a consumer would leave out records with no word.';
"""


def upgrade() -> None:
    """
    Add the rule, with its comment.
    """
    op.execute(OFFSETS_FOLLOW)


def downgrade() -> None:
    """
    Drop the rule. No row changes.
    """
    op.execute("ALTER TABLE consumer_offsets DROP CONSTRAINT consumer_offsets_follow")
