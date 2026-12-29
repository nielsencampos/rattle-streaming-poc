"""
Alembic Environment

Runs the migrations on the PostgreSQL of `docker/docker-compose.yml`, as the user that owns the
tables. SQLAlchemy is here only because Alembic needs it: the migrations are plain SQL.
"""

import os

from alembic import context
from sqlalchemy import URL, create_engine, pool


def database_url() -> URL:
    """
    Build the address of the database from the same variables as Docker Compose.

    Returns:
        URL: The address, with the password of the owner.

    Raises:
        KeyError: If the password is not in the environment.
    """
    return URL.create(
        "postgresql+psycopg",
        username="tremor_owner",
        password=os.environ["POSTGRES_OWNER_PASSWORD"],
        host="127.0.0.1",
        port=int(os.environ.get("TREMOR_POSTGRES_PORT") or "5432"),
        database="tremor",
    )


def run_migrations() -> None:
    """
    Run the migrations in one transaction: if one fails, the database stays as it was.
    """
    engine = create_engine(database_url(), poolclass=pool.NullPool)

    with engine.connect() as connection:
        context.configure(connection=connection)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Only online: --sql is not supported.")

run_migrations()
