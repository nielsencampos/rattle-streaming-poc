"""
What the consumer and the MCP server may do in each table

`docker/postgres/create-users.sql` creates the users.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23
"""

from typing import Final

from alembic import op

revision: Final[str] = "0003"
down_revision: Final[str | None] = "0002"

# ON CONFLICT with a target has to read the columns of the target, so SELECT comes with INSERT.
# Nobody but the owner may delete.
CONSUMER: Final[str] = """
GRANT SELECT, INSERT, UPDATE ON earthquakes, consumer_offsets TO tremor_consumer;
GRANT SELECT, INSERT ON earthquake_revisions TO tremor_consumer;
GRANT INSERT ON rejected_events TO tremor_consumer;
"""

MCP: Final[str] = """
GRANT SELECT
    ON earthquakes, current_earthquakes, earthquake_revisions, rejected_events
    TO tremor_mcp;
"""


def upgrade() -> None:
    """
    Give each user what its job needs.
    """
    op.execute(CONSUMER)
    op.execute(MCP)


def downgrade() -> None:
    """
    Take everything back.
    """
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM tremor_consumer, tremor_mcp")
