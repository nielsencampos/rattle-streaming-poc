# 10. Alembic, with plain SQL

**English** · [Português (Brasil)](0010-alembic-with-plain-sql.pt-BR.md) · [Español (Latinoamérica)](0010-alembic-with-plain-sql.es-419.md)

**Accepted**, on 2026-12-23 · [All decisions](README.md)

## Context

The database needs four tables, a view, comments on everything and the permissions of three users. All of it will change over time, on databases that already have data.

## Options

- **One `.sql` file that the image of PostgreSQL runs.** The simplest. It runs only when the volume is empty, so it cannot change a table later.
- **Alembic with models of SQLAlchemy.** It writes the migrations by comparing models with the database. The program that uses the tables is in Rattle, so the models would exist only for that.
- **Alembic with plain SQL.** Numbered steps, and each one is the SQL that will run.

## Decision

Alembic 1.20.1 with plain SQL, as in Dummy User Manager. The three users are the exception: a file that the image runs creates them, because it takes a superuser and their passwords. What each user may do in each table is in the migrations.

## Consequences

- The SQL in the migrations is the one that was reviewed in the plan.
- All pending migrations run in one transaction: if one fails, the database stays as it was.
- SQLAlchemy comes along, only to open the connection.
- Each step back is written by hand, and a test runs all of them.
- A new password in `.env` does not reach a database that already exists. It has to be changed there too.
