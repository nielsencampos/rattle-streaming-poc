"""
Tests of `docs/data-model.md`: in the three languages, the page is equal to the migrated database.
"""

import re
from collections.abc import Iterable

import pytest

from conftest import Connect
from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate

PAGE = ROOT / "docs" / "data-model.md"
LANGUAGES = (ENGLISH, *TRANSLATIONS)
NOT_EMPTY = ("No", "Não")
PRIVILEGES = "SELECT INSERT UPDATE DELETE TRUNCATE REFERENCES TRIGGER MAINTAIN".split()
VIEW = "current_earthquakes"

COLUMNS = """
SELECT relname, attname,
    replace(format_type(atttypid, atttypmod), 'timestamp with time zone', 'timestamptz'),
    attnotnull, coalesce(pg_get_expr(adbin, adrelid), ''),
    coalesce((SELECT string_agg(pg_get_constraintdef(oid), ' ') FROM pg_constraint
        WHERE conrelid = attrelid AND contype = 'c' AND conkey = ARRAY[attnum]), '')
FROM pg_attribute
JOIN pg_class ON pg_class.oid = attrelid AND relkind = 'r'
LEFT JOIN pg_attrdef ON adrelid = attrelid AND adnum = attnum
WHERE relnamespace = 'public'::regnamespace AND attnum > 0
ORDER BY relname, attnum
"""
RULES = """
SELECT relname, pg_get_constraintdef(pg_constraint.oid)
FROM pg_constraint
JOIN pg_class ON pg_class.oid = conrelid
WHERE connamespace = 'public'::regnamespace AND contype = 'c' AND cardinality(conkey) > 1
"""
COMMENTS = """
SELECT relname, coalesce(attname, ''), description
FROM pg_description
JOIN pg_class ON classoid = 'pg_class'::regclass AND pg_class.oid = objoid
LEFT JOIN pg_attribute ON attrelid = objoid AND attnum = objsubid AND attnum > 0
WHERE relnamespace = 'public'::regnamespace AND relname <> 'current_earthquakes' OR
    relname = 'current_earthquakes' AND objsubid = 0
"""
ALLOWED = """
SELECT relname, rolname, array_agg(privilege ORDER BY privilege)
FROM pg_class, pg_roles, unnest(%s::text[]) AS privilege
WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'v') AND rolname LIKE 'tremor%%'
    AND has_table_privilege(rolname, pg_class.oid, privilege)
GROUP BY relname, rolname
"""

# The rows of a table of the page: each one is its cells.
type Rows = list[list[str]]


def read(language: str) -> str:
    """
    Read the page in a language.

    Args:
        language (str): Which one.

    Returns:
        str: The text of the page.
    """
    return translate(PAGE, language).read_text(encoding="utf-8")


def tables(text: str) -> list[Rows]:
    """
    Read the Markdown tables of a text, without their headers.

    Args:
        text (str): Any Markdown.

    Returns:
        list[Rows]: The rows of each table, and the cells of each row.
    """
    return [
        [[cell.strip() for cell in line.strip("|").split("|")] for line in block.splitlines()[2:]]
        for block in re.findall(r"(?:^\|.*\n?)+", text, re.MULTILINE)
    ]


def codes(cell: str) -> list[str]:
    """
    List what is between backticks in a cell.

    Args:
        cell (str): The text of the cell.

    Returns:
        list[str]: Each text, without its backticks.
    """
    return re.findall(r"`([^`]+)`", cell)


def sections(text: str) -> dict[str, str]:
    """
    Split the page into the sections whose title is the name of a table or view.

    Args:
        text (str): The page.

    Returns:
        dict[str, str]: The text of each section, by the name of its table or view.
    """
    return dict(re.findall(r"^## `(\w+)`\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL))


def columns(text: str) -> Iterable[tuple[str, list[str]]]:
    """
    Give each row that describes a column, with the name of its table.

    Args:
        text (str): The page.

    Yields:
        tuple[str, list[str]]: The name of the table, and the cells of the row. The view is left
            out.
    """
    for table, section in sorted(sections(text).items()):
        if table != VIEW:
            yield from ((table, row) for row in tables(section)[0])


@pytest.mark.parametrize("language", LANGUAGES)
def test_columns(connect: Connect, language: str) -> None:
    """
    Each column is there, in order, with its type, whether it may be empty, default and limits.

    Args:
        connect (Connect): Opens a connection to the database.
        language (str): The language of the page.
    """
    real = [
        (table, name, type_, not_null, default, sorted(re.findall(r"-?\d+", limits)))
        for table, name, type_, not_null, default, limits in connect("owner").execute(COLUMNS)
    ]
    written = [
        (
            table,
            *codes(name),
            *codes(type_),
            re.split(r"\W", empty)[0] in NOT_EMPTY,
            "".join(codes(default)),
            sorted(codes(limits)),
        )
        for table, (name, type_, empty, default, limits, _, _) in columns(read(language))
    ]

    assert written == real


@pytest.mark.parametrize("language", LANGUAGES)
def test_rules_of_more_than_one_column(connect: Connect, language: str) -> None:
    """
    Each one is in the section of its table, as PostgreSQL writes it but for the parentheses.

    Args:
        connect (Connect): Opens a connection to the database.
        language (str): The language of the page.
    """
    written = {
        (table, rule)
        for table, text in sections(read(language)).items()
        for rule in re.findall(r"`CHECK (.+?)`", text)
    }
    real = {
        (table, f"({re.sub('[()]', '', rule.removeprefix('CHECK '))})")
        for table, rule in connect("owner").execute(RULES)
    }

    assert written == real


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_cell_is_filled(language: str) -> None:
    """
    Nothing is left without its source or its description.

    Args:
        language (str): The language of the page.
    """
    assert [row for _, row in columns(read(language)) if not all(row)] == []


def test_descriptions(connect: Connect) -> None:
    """
    In English, each description starts with the comment of the database.

    Args:
        connect (Connect): Opens a connection to the database.
    """
    text = read(ENGLISH)
    written = {(table, ""): " ".join(body.split()) for table, body in sections(text).items()}
    written |= {(table, codes(row[0])[0]): row[-1] for table, row in columns(text)}
    real = {(table, name): text for table, name, text in connect("owner").execute(COMMENTS)}

    assert set(written) == set(real)
    assert [key for key in real if not written[key].replace("`", "").startswith(real[key])] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_indexes(connect: Connect, language: str) -> None:
    """
    Each index is there, on its table and columns, and with its condition.

    Args:
        connect (Connect): Opens a connection to the database.
        language (str): The language of the page.
    """
    rows = tables(read(language))[-1]
    real = connect("owner").execute("SELECT indexname, indexdef FROM pg_indexes").fetchall()
    ours = {(name, sql.split(" ON public.")[1]) for name, sql in real if " ON public." in sql}

    assert {
        (codes(name)[0], codes(on)[0].replace(" (", " USING btree (", 1)) for name, on, _ in rows
    } == ours


@pytest.mark.parametrize("language", LANGUAGES)
def test_permissions(connect: Connect, language: str) -> None:
    """
    What each user may do in each table is what the database allows. The owner may do everything.

    Args:
        connect (Connect): Opens a connection to the database.
        language (str): The language of the page.
    """
    rows = tables(read(language))[-2]
    real = {
        (table, user): allowed
        for table, user, allowed in connect("owner").execute(ALLOWED, [PRIVILEGES])
    }
    written = {
        (codes(table)[0], user): sorted(codes(cell))
        for table, consumer, mcp in rows
        for user, cell in (("tremor_consumer", consumer), ("tremor_mcp", mcp))
        if codes(cell)
    }

    assert {key: value for key, value in real.items() if key[1] != "tremor_owner"} == written
    assert {table for table, _ in real} == {codes(row[0])[0] for row in rows}
