"""
Check Text

Checks the grammar and spelling of the docs, in English, Brazilian Portuguese and Latin American
Spanish, with a local LanguageTool server.

Any match that `scripts/text_check.toml` does not allow fails the check. What is not prose (code,
link targets, table rules, names of files) is not checked, and neither is CLAUDE.md, which is made
of commands and names. The names of the docs give their languages.

Start the server first with `scripts/languagetool.sh`, which needs Java 17 or newer. In `python/`:

    uv run python ../scripts/check_text.py [--url http://127.0.0.1:8081] [files...]
"""

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from doc_files import ROOT, find_docs, split_language

CONFIG: Final[Path] = ROOT / "scripts" / "text_check.toml"
DEFAULT_URL: Final[str] = "http://127.0.0.1:8081"
WORKERS: Final[int] = 4  # docs sent at the same time
NOT_CHECKED: Final[frozenset[str]] = frozenset({"CLAUDE.md"})
# LanguageTool's code for each language. It has no Latin American Spanish, only plain Spanish.
LANGUAGETOOL_CODES: Final[dict[str, str]] = {"en-US": "en-US", "pt-BR": "pt-BR", "es-419": "es"}

# Markdown that is not prose, by what it stands for in a sentence: a word (inline code, URLs, a
# link whose text is a path, snake_case, names of files), a paragraph break (the bar between two
# table cells) or nothing (HTML, link brackets and targets, table rules, and the marks of
# headings, lists, quotes and emphasis).
_TARGET: Final[str] = r"\]\((?:[^()\n]|\([^()\n]*\))*\)"
MARKUP: Final[re.Pattern[str]] = re.compile(
    r"(?P<word>`[^`\n]*(?:\n[^`\n]*)?`|<https?://[^>\n]+>|https?://[^\s)]+"
    rf"|\[[^\]\s]*[./][^\]\s]*{_TARGET}|\b\w+_\w+\b"
    r"|[\w.*/-]+\.(?:md|json|yml|yaml|toml|py|sh|lock|antt)\b"
    r"|(?<![\w/])\.?[\w.-]+/(?:[\w.*{}-]+/?)*)"
    r"|(?P<none><!--.*?-->|<[^>\n]+>|!?\[(?=[^\]\n]*\]\()"
    rf"|{_TARGET}"
    r"|^[ \t>]*\|?(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*:?-*:?[ \t]*$"
    r"|^>[ \t]*\[![A-Z]+\]|^[ \t]*>[ \t]?"
    r"|^#{1,6} |^[ \t]*(?:[-*]|\d+\.) (?:\[[ x]\] )?|^[ \t]+|\*\*?)"
    r"|(?P<cell>[ \t]*\|[ \t]*)",
    re.DOTALL | re.MULTILINE,
)
STANDS_FOR: Final[dict[str, str]] = {"word": "X", "none": "", "cell": "\n\n"}
CODE_BLOCK: Final[re.Pattern[str]] = re.compile(
    r"^[ \t]*```.*?(?:^[ \t]*```[ \t]*$\n?|\Z)", re.DOTALL | re.MULTILINE
)
WORD: Final[re.Pattern[str]] = re.compile(r"[\w'’-]+")
# "a" or "an" depends on how the next word sounds, and LanguageTool reads "X" in place of code.
ARTICLE_RULE: Final[str] = "EN_A_VS_AN"

# A chunk of text: (is_markup, chunk, what LanguageTool reads in its place).
type Part = tuple[bool, str, str]


@dataclass(frozen=True)
class Finding:
    """
    One thing that LanguageTool points out in a doc.
    """

    rule: str
    is_spelling: bool
    text: str
    line: int
    before_code: bool
    message: str
    fixes: tuple[str, ...]


class Rules:
    """
    What `scripts/text_check.toml` allows in one language.
    """

    def __init__(self, config: dict[str, Any], language: str) -> None:
        """
        Read the lists of a language, joined with the ones for all of them.

        Args:
            config (dict[str, Any]): The parsed file.
            language (str): The language.
        """
        self.words: set[str] = {*config["allow"]["all"], *config["allow"][language]}
        self.disabled: set[str] = set(config["disabled"][language])
        self.ignored: set[tuple[str, str]] = {
            (item["rule"], item["text"]) for item in config["ignore"][language]
        }

    def allow(self, finding: Finding) -> bool:
        """
        Tell whether a finding is not an error for this project.

        Args:
            finding (Finding): What LanguageTool found.

        Returns:
            bool: True when it is allowed.
        """
        if finding.rule in self.disabled or (finding.rule, finding.text) in self.ignored:
            return True

        if finding.rule == ARTICLE_RULE and finding.before_code:
            return True

        words: list[str] = WORD.findall(finding.text) or [finding.text]
        is_known: bool = finding.text in self.words or self.words.issuperset(words)

        return finding.is_spelling and is_known


def split_inline(text: str) -> list[Part]:
    """
    Split prose into text and inline markup.

    Args:
        text (str): Markdown with no fenced code block.

    Returns:
        list[Part]: The chunks, which join back into the text.
    """
    parts: list[Part] = []
    last: int = 0

    for match in MARKUP.finditer(text):
        parts.append((False, text[last : match.start()], ""))
        parts.append((True, match.group(), STANDS_FOR[match.lastgroup or "none"]))
        last = match.end()

    parts.append((False, text[last:], ""))

    return [part for part in parts if part[1]]


def split_markdown(text: str) -> list[Part]:
    """
    Split a Markdown file into prose and markup. A fenced code block reads as a paragraph break.

    Args:
        text (str): The whole file.

    Returns:
        list[Part]: The chunks, which join back into the text.
    """
    parts: list[Part] = []
    last: int = 0

    for block in CODE_BLOCK.finditer(text):
        parts += split_inline(text[last : block.start()])
        parts.append((True, block.group(), "\n\n"))
        last = block.end()

    return parts + split_inline(text[last:])


def ask_languagetool(url: str, language: str, parts: list[Part]) -> list[dict[str, Any]]:
    """
    Send a text to LanguageTool.

    Args:
        url (str): The server's base URL.
        language (str): The language of the text.
        parts (list[Part]): The text as chunks.

    Returns:
        list[dict[str, Any]]: LanguageTool's matches, with offsets in UTF-16 units.

    Raises:
        urllib.error.URLError: If the server cannot be reached.
    """
    annotation: list[dict[str, str]] = [
        {"markup": chunk, "interpretAs": reads} if is_markup else {"text": chunk}
        for is_markup, chunk, reads in parts
    ]
    fields: dict[str, str] = {
        "language": LANGUAGETOOL_CODES[language],
        "data": json.dumps({"annotation": annotation}),
    }
    body: bytes = urllib.parse.urlencode(fields).encode()

    with urllib.request.urlopen(f"{url}/v2/check", body, timeout=120) as response:
        matches: list[dict[str, Any]] = json.load(response)["matches"]

    return matches


def to_finding(match: dict[str, Any], text: str) -> Finding:
    """
    Turn a match of LanguageTool into a finding.

    Args:
        match (dict[str, Any]): The match, with its offset in UTF-16 units.
        text (str): The whole doc.

    Returns:
        Finding: The finding, with its text and line.
    """
    utf16: bytes = text.encode("utf-16-le")
    start: int = 2 * match["offset"]
    end: int = start + 2 * match["length"]

    return Finding(
        rule=match["rule"]["id"],
        is_spelling=match["rule"]["issueType"] == "misspelling",
        text=utf16[start:end].decode("utf-16-le"),
        line=1 + utf16[:start].decode("utf-16-le").count("\n"),
        before_code=utf16[end:].decode("utf-16-le").lstrip().startswith("`"),
        message=match["message"],
        fixes=tuple(fix["value"] for fix in match["replacements"][:3]),
    )


def check_doc(path: Path, url: str, config: dict[str, Any]) -> list[str]:
    """
    Check one doc.

    Args:
        path (Path): The doc.
        url (str): The LanguageTool server's base URL.
        config (dict[str, Any]): The parsed `text_check.toml`.

    Returns:
        list[str]: One message per error.

    Raises:
        urllib.error.URLError: As in `ask_languagetool`.
    """
    language: str = split_language(path)[1]
    text: str = path.read_text(encoding="utf-8")
    rules: Rules = Rules(config, language)
    matches: list[dict[str, Any]] = ask_languagetool(url, language, split_markdown(text))
    findings: list[Finding] = [to_finding(match, text) for match in matches]

    return [
        f"{path}:{found.line}: [{language}] {found.rule} '{found.text}': {found.message}"
        f" Suggestions: {', '.join(found.fixes) or 'none'}"
        for found in findings
        if not rules.allow(found)
    ]


def main(arguments: list[str] | None = None) -> int:
    """
    Check the docs and print the errors.

    Args:
        arguments (list[str] | None): The options and files; None reads the command line.

    Returns:
        int: 0 when there are no errors, 1 otherwise.

    Raises:
        urllib.error.URLError: As in `check_doc`.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description="Check the docs' texts.")
    parser.add_argument("--url", default=os.environ.get("LANGUAGETOOL_URL", DEFAULT_URL))
    parser.add_argument("paths", nargs="*", type=Path, help="only these files")
    options: argparse.Namespace = parser.parse_args(arguments)
    docs: list[Path] = options.paths or [
        path for path in find_docs(ROOT) if path.name not in NOT_CHECKED
    ]
    config: dict[str, Any] = tomllib.loads(CONFIG.read_text(encoding="utf-8"))

    with ThreadPoolExecutor(WORKERS) as pool:
        results = pool.map(lambda path: check_doc(path, options.url, config), docs)
        errors: list[str] = [error for result in results for error in result]

    print("\n".join([*errors, f"{len(errors)} text error(s) in {len(docs)} docs."]))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
