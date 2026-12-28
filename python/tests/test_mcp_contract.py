"""
Tests of testdata/mcp-v1/, the contract of the three MCP servers, against a real PostgreSQL and the
texts of docs/mcp.md. The servers have tests of their own.
"""

import json
import re
from typing import Any

import psycopg
import pytest

from conftest import Stack
from doc_files import ENGLISH, ROOT, TRANSLATIONS, translate

FOLDER = ROOT / "testdata" / "mcp-v1"
TOOLS: dict[str, dict[str, Any]] = {
    one["name"]: one
    for one in json.loads((FOLDER / "tools.json").read_text(encoding="utf-8"))["tools"]
}
CASES: list[dict[str, Any]] = json.loads((FOLDER / "cases.json").read_text(encoding="utf-8"))[
    "cases"
]
QUERIES: dict[str, str] = {
    path.stem: path.read_text(encoding="utf-8") for path in (FOLDER / "queries").glob("*.sql")
}
UNKNOWN = "unknown argument: "


def test_the_answers_come_from_the_queries(migrated: Stack) -> None:
    """
    Over the rows of the examples, each query gives the answer of its case, as `tremor_mcp`.

    Args:
        migrated (Stack): The containers, with the tables.
    """
    with psycopg.connect(
        host="127.0.0.1",
        port=migrated.environment["TREMOR_POSTGRES_PORT"],
        dbname="tremor",
        user="postgres",
        password=migrated.environment["POSTGRES_ADMIN_PASSWORD"],
    ) as admin:
        admin.execute("DELETE FROM earthquakes")
        admin.execute("DELETE FROM earthquake_revisions")
        admin.execute("DELETE FROM rejected_events")
        admin.execute((FOLDER / "rows.sql").read_bytes())
        # Another time zone and format, since the answer must not depend on them.
        admin.execute("SET LOCAL TimeZone = 'America/Sao_Paulo'")
        admin.execute("SET LOCAL DateStyle = 'SQL, DMY'")
        admin.execute("SET LOCAL ROLE tremor_mcp")
        admin.execute("SET TRANSACTION READ ONLY")
        cursor = psycopg.RawCursor(admin)

        for case in CASES:
            if "query" not in case:
                continue

            cursor.execute(QUERIES[case["query"]].encode(), case["values"])
            row = cursor.fetchone()
            answer = None if row is None else re.sub(r'"now":"[^"]+"', '"now":"NOW"', row[0])

            assert (case["name"], answer) == (case["name"], case.get("answer"))
            assert cursor.fetchone() is None
            assert answer is None or json.loads(answer) is not None

        admin.rollback()


def test_the_queries_start_with_select() -> None:
    """
    The client in Rattle takes only these as a question (ADR 35). A WITH goes inside, where
    PostgreSQL refuses one that writes.
    """
    assert QUERIES
    assert [name for name, sql in QUERIES.items() if not sql.startswith("SELECT ")] == []


def test_each_case_has_one_end() -> None:
    """A case has an answer or an error, and only what asks PostgreSQL has an answer."""
    assert len({one["name"] for one in CASES}) == len(CASES)
    assert {one["query"] for one in CASES if "query" in one} == set(QUERIES)
    assert {one["tool"] for one in CASES} == set(TOOLS)

    for case in CASES:
        assert ("answer" in case) != ("error" in case), case["name"]
        assert "query" in case or "error" in case, case["name"]
        assert ("arguments" in case) != ("arguments_text" in case), case["name"]
        assert ("query" in case) == ("values" in case), case["name"]


def test_the_good_cases_follow_the_schemas() -> None:
    """What the schema asks for, and what it refuses by name, is what the cases do."""
    for case in CASES:
        schema = TOOLS[case["tool"]]["inputSchema"]
        given = case.get("arguments", {})
        unknown = set(given) - set(schema["properties"])

        assert bool(unknown) == case.get("error", "").startswith(UNKNOWN), case["name"]
        assert "query" not in case or set(schema.get("required", ())) <= set(given), case["name"]

        for name, value in given.items():
            rule = schema["properties"].get(name, {})

            if "query" in case and "pattern" in rule and value is not None:
                assert re.fullmatch(rule["pattern"], value), case["name"]


def test_the_tools() -> None:
    """They are in the order of the alphabet, only read, and take nothing that they do not name."""
    assert list(TOOLS) == sorted(TOOLS)

    for tool in TOOLS.values():
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["inputSchema"]["additionalProperties"] is False


@pytest.mark.parametrize("language", (ENGLISH, *TRANSLATIONS))
def test_the_page(language: str) -> None:
    """
    docs/mcp.md has each tool, each argument and each sentence, exactly as they are.

    Args:
        language (str): The language of the page.
    """
    page = translate(ROOT / "docs" / "mcp.md", language).read_text(encoding="utf-8")
    first_cells = "\n".join(re.findall(r"^\| (`.+?`) \|", page, re.MULTILINE))
    errors = {one["error"] for one in CASES if "error" in one}

    for tool in TOOLS.values():
        names = list(tool["inputSchema"]["properties"])
        assert f"`{tool['name']}`" in first_cells
        assert all(f"`{name}`" in first_cells for name in names)

        last = " and ".join(filter(None, (", ".join(names[:-1]), *names[-1:])))
        ending = f"takes only {last}" if names else "takes none"
        errors.discard(f"{UNKNOWN}{tool['name']} {ending}")

    assert not {one for one in errors if f"`{one}`" not in page}
    # The sentences of the page that a value may cause are all in the cases.
    values = page.split("\n## ")[4]
    listed = set(re.findall(r"^\| `(.+?)` \|", values, re.MULTILINE))
    assert {one for one in listed if not one.startswith(UNKNOWN)} <= errors
