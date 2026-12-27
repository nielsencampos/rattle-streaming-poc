"""
Tests of `scripts/check_text.py`, with a small server in the place of LanguageTool.
"""

import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import parse_qs

import pytest

import check_text
import doc_files

CONFIG: dict[str, Any] = {
    "allow": {"all": ["Kafka"], "en-US": ["upsert"]},
    "ignore": {"en-US": [{"text": "4.0", "rule": "DECIMAL"}]},
    "disabled": {"en-US": ["TASTE"]},
}


class FakeLanguageTool(BaseHTTPRequestHandler):
    """
    Answers like LanguageTool, and calls every "qqq" a spelling error.
    """

    def do_POST(self) -> None:
        """
        Answer one check.
        """
        fields = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        parts = json.loads(fields["data"][0])["annotation"]
        text = "".join(part.get("text") or part["markup"] for part in parts)
        prose = "".join(part.get("text") or " " * len(part["markup"]) for part in parts)
        matches = []

        if "qqq" in prose:
            offset = len(text[: prose.index("qqq")].encode("utf-16-le")) // 2
            matches.append(
                {
                    "offset": offset,
                    "length": 3,
                    "message": f"Typo in {fields['language'][0]}.",
                    "rule": {"id": "SPELLING", "issueType": "misspelling"},
                    "replacements": [{"value": "the"}],
                }
            )

        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"matches": matches}).encode())

    def log_message(self, format: str, *args: Any) -> None:
        """
        Keep the output of the tests clean: nothing is written.

        Args:
            format (str): What the server would write.
            *args (Any): The values for it.
        """


@pytest.fixture
def url() -> Iterator[str]:
    """
    Start the server on a free port, and stop it after the test.

    Yields:
        str: Its address.
    """
    with HTTPServer(("127.0.0.1", 0), FakeLanguageTool) as server:
        Thread(target=server.serve_forever).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


def finding(rule: str, text: str, *, spelling: bool = False, code: bool = False) -> Any:
    """
    Build a finding with only what the rules look at.

    Args:
        rule (str): The rule of LanguageTool.
        text (str): What it found.
        spelling (bool): Whether it is a spelling error.
        code (bool): Whether it touches code.

    Returns:
        Any: The finding, on the first line.
    """
    return check_text.Finding(rule, spelling, text, 1, code, "message", ())


def read_by_languagetool(text: str) -> str:
    """
    Join what LanguageTool reads from a Markdown text.

    Args:
        text (str): The Markdown.

    Returns:
        str: The prose, with what takes the place of the code.
    """
    return "".join(
        reads if is_markup else chunk for is_markup, chunk, reads in check_text.split_markdown(text)
    )


@pytest.mark.parametrize(
    ("markdown", "read"),
    [
        ("Run `uv sync` now.", "Run X now."),
        ("A [link](page.md) here.", "A link here."),
        ("# Title", "Title"),
        ("- [ ] **Bold** item", "Bold item"),
        ("Before\n```sql\nSELECT 1;\n```\nAfter", "Before\n\n\nAfter"),
        ("Before\n```sql\nnever closed", "Before\n\n\n"),
        ("|a|b|\n|---|---|", "\n\na\n\nb\n\n\n"),
        ("The event_id of docs/adr/ in plan.md", "The X of X in X"),
    ],
)
def test_split_markdown(markdown: str, read: str) -> None:
    """
    Only prose is read, and the chunks join back into the text.

    Args:
        markdown (str): The text of a doc.
        read (str): What LanguageTool has to read of it.
    """
    assert read_by_languagetool(markdown) == read
    assert "".join(chunk for _, chunk, _ in check_text.split_markdown(markdown)) == markdown


@pytest.mark.parametrize(
    ("found", "allowed"),
    [
        (finding("SPELLING", "Kafka", spelling=True), True),
        (finding("SPELLING", "upsert", spelling=True), True),
        (finding("SPELLING", "Kafka qqq", spelling=True), False),
        (finding("SPELLING", "!", spelling=True), False),
        (finding("GRAMMAR", "Kafka"), False),
        (finding("TASTE", "anything"), True),
        (finding("DECIMAL", "4.0"), True),
        (finding("DECIMAL", "5.0"), False),
        (finding("EN_A_VS_AN", "a", code=True), True),
        (finding("EN_A_VS_AN", "a"), False),
    ],
)
def test_rules(found: check_text.Finding, allowed: bool) -> None:
    """
    A word is allowed only as a spelling error, and an ignored text only in its rule.

    Args:
        found (check_text.Finding): What LanguageTool found.
        allowed (bool): Whether the rules allow it.
    """
    assert check_text.Rules(CONFIG, "en-US").allow(found) is allowed


def test_errors_have_a_line(url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    An error shows its line and language, even after an emoji, which takes two UTF-16 units.

    Args:
        url (str): The address of the server.
        tmp_path (Path): Where the doc is written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    doc = tmp_path / "page.es-419.md"
    doc.write_text("# 🌎 `qqq`\n\nIs qqq end.\n", encoding="utf-8")

    assert check_text.main(["--url", url, str(doc)]) == 1

    output = capsys.readouterr().out

    assert "page.es-419.md:3: [es-419] SPELLING 'qqq': Typo in es. Suggestions: the" in output
    assert "1 text error(s) in 1 docs." in output


def test_every_doc_is_checked(url: str, capsys: pytest.CaptureFixture[str]) -> None:
    """
    With no file in the command, all the docs of the project are read, but not CLAUDE.md.

    Args:
        url (str): The address of the server.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    docs = doc_files.find_docs(doc_files.ROOT)
    expected = [doc for doc in docs if doc.name != "CLAUDE.md"]

    assert check_text.main(["--url", url]) == 0
    assert f"0 text error(s) in {len(expected)} docs." in capsys.readouterr().out
