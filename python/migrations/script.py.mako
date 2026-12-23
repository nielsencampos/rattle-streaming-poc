"""
${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date.date()}
"""

from typing import Final

from alembic import op

revision: Final[str] = ${repr(up_revision)}
down_revision: Final[str | None] = ${repr(down_revision)}


def upgrade() -> None:
    """
    Say what it does.
    """
    ${upgrades if upgrades else "op.execute(...)"}


def downgrade() -> None:
    """
    Undo it.
    """
    ${downgrades if downgrades else "op.execute(...)"}
