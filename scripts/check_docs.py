"""
Check Docs

Checks what holds the docs together in their three languages, with no network and no server:

- every relative link, image and anchor points to something that exists;
- every English doc has its translations, and each one has the same headings, tables and code
  blocks, in the same order. Code must be equal, except in the `text` and `mermaid` blocks, which
  have words to translate;
- every doc links to its other languages, and otherwise only to docs in its own language;
- the name of a page in `docs/` is lowercase, with hyphens;
- the tree of the project, in `docs/architecture.md`, has every folder of the first two levels, and
  nothing that does not exist. What Git ignores does not count.

CLAUDE.md is in English only, so only its links are checked. Grammar and spelling are the job of
`scripts/check_text.py`. In `python/`:

    uv run python ../scripts/check_docs.py
"""

import re
import subprocess
import sys
from itertools import zip_longest
from pathlib import Path
from typing import Final
from urllib.parse import unquote

from doc_files import ENGLISH, ROOT, TRANSLATIONS, find_docs, split_language, translate

ENGLISH_ONLY: Final[frozenset[str]] = frozenset({"CLAUDE.md"})
TRANSLATED_CODE: Final[frozenset[str]] = frozenset({"text", "mermaid"})

PAGE_NAME: Final[re.Pattern[str]] = re.compile(r"[a-z0-9.]+(?:-[a-z0-9.]+)*|README")
CODE_BLOCK: Final[re.Pattern[str]] = re.compile(
    r"^[ \t]*```([^\s`]*)[^\n`]*$\n(.*?)(?:^[ \t]*```[ \t]*$|\Z)", re.DOTALL | re.MULTILINE
)
CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`[^`]*`")
HEADING: Final[re.Pattern[str]] = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)
TABLE: Final[re.Pattern[str]] = re.compile(
    r"^\|((?:[ \t]*:?-+:?[ \t]*\|)+)[ \t]*$((?:\n\|.*)*)", re.MULTILINE
)
# An inline link, with or without a title, a reference (`[name]: target`) or an HTML attribute.
LINK: Final[re.Pattern[str]] = re.compile(
    r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|^\[[^\]]+\]:[ \t]*(\S+)|\b(?:src|href)=\"([^\"]+)\"",
    re.MULTILINE,
)
EXTERNAL: Final[re.Pattern[str]] = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)

# The tree of the project: the only `text` block of its page, with two spaces for each level.
TREE_PAGE: Final[str] = "docs/architecture.md"
TREE_LEVELS: Final[int] = 2

# A piece of a doc: (line number, what it is).
type Block = tuple[int, str]


def line_at(text: str, position: int) -> int:
    """
    Give the line number of a position in a text.

    Args:
        text (str): The text.
        position (int): The index of a character.

    Returns:
        int: The line, from 1.
    """
    return text.count("\n", 0, position) + 1


def blank(match: re.Match[str]) -> str:
    """
    Replace what was matched with its line breaks only, so the line numbers stay right.

    Args:
        match (re.Match[str]): What to blank.

    Returns:
        str: The line breaks.
    """
    return "\n" * match.group().count("\n")


def code_blocks(text: str) -> list[Block]:
    """
    List the code blocks of a doc.

    Args:
        text (str): The whole file.

    Returns:
        list[Block]: Each one by its language, then its lines when they are not to be translated.
    """
    blocks: list[Block] = []

    for match in CODE_BLOCK.finditer(text):
        start: int = line_at(text, match.start())
        blocks.append((start, f"code block ({match.group(1) or 'no language'})"))

        if match.group(1) not in TRANSLATED_CODE:
            code: list[str] = match.group(2).splitlines()
            blocks += [(number, f"code '{line}'") for number, line in enumerate(code, start + 1)]

    return blocks


def structure(text: str) -> list[Block]:
    """
    List the headings, code blocks and tables of a doc.

    Args:
        text (str): The whole file.

    Returns:
        list[Block]: The blocks, in order.
    """
    prose: str = CODE_BLOCK.sub(blank, text)
    headings: list[Block] = [
        (line_at(prose, match.start()), f"level {len(match.group(1))} heading")
        for match in HEADING.finditer(prose)
    ]
    tables: list[Block] = [
        (
            line_at(prose, match.start()),
            f"table ({match.group(1).count('|')} columns, {match.group(2).count(chr(10))} rows)",
        )
        for match in TABLE.finditer(prose)
    ]

    return sorted(headings + tables + code_blocks(text))


def anchors(text: str) -> set[str]:
    """
    Build the anchors that GitHub gives to the headings of a doc.

    Args:
        text (str): The whole file.

    Returns:
        set[str]: The anchors, with `-1`, `-2` and so on for the repeated ones.
    """
    seen: dict[str, int] = {}
    found: set[str] = set()

    for heading in HEADING.finditer(CODE_BLOCK.sub(blank, text)):
        title: str = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.group(2))
        slug: str = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        repeated: int = seen.get(slug, 0)
        seen[slug] = repeated + 1
        found.add(f"{slug}-{repeated}" if repeated else slug)

    return found


def links(text: str) -> list[tuple[int, str]]:
    """
    List the relative links, images and anchors of a doc, leaving out the ones in code.

    Args:
        text (str): The whole file.

    Returns:
        list[tuple[int, str]]: The line number and the target of each one.
    """
    prose: str = CODE_SPAN.sub(blank, CODE_BLOCK.sub(blank, text))
    found: list[tuple[int, str]] = [
        (line_at(prose, match.start()), match.group(match.lastindex or 0))
        for match in LINK.finditer(prose)
    ]

    return [(line, link) for line, link in found if not EXTERNAL.match(link)]


def resolve(path: Path, link: str) -> tuple[Path, str]:
    """
    Split a link into the file and the anchor that it points to.

    Args:
        path (Path): The doc that has the link.
        link (str): The target, as written.

    Returns:
        tuple[Path, str]: The file, whether it exists or not, and the anchor, or an empty text.
    """
    file, _, anchor = unquote(link).partition("#")

    return ((path.parent / file).resolve() if file else path), anchor


def link_error(path: Path, link: str, root: Path) -> str | None:
    """
    Say what is wrong with a link.

    Args:
        path (Path): The doc that has the link.
        link (str): The target, as written.
        root (Path): The folder of the project.

    Returns:
        str | None: The error, or None when the link is right.
    """
    target, anchor = resolve(path, link)

    if not target.is_relative_to(root) or not target.exists():
        return f"broken link: {link}"

    if anchor and (target.is_dir() or anchor not in anchors(target.read_text(encoding="utf-8"))):
        return f"no such heading: {link}"

    english, language = split_language(path)
    own: Path = translate(split_language(target)[0], language)
    is_other_page: bool = split_language(target)[0] != english

    if target.suffix == ".md" and is_other_page and target != own and own.exists():
        return f"links to {link} instead of {own.name}"

    return None


def check_links(path: Path, root: Path) -> list[str]:
    """
    Check the links of a doc, the ones to its other languages included.

    Args:
        path (Path): The doc.
        root (Path): The folder of the project.

    Returns:
        list[str]: The errors.
    """
    found: list[tuple[int, str]] = links(path.read_text(encoding="utf-8"))
    name: Path = path.relative_to(root)
    errors: list[str] = [
        f"{name}:{line}: {error}" for line, link in found if (error := link_error(path, link, root))
    ]
    linked: set[Path] = {path, *(resolve(path, link)[0] for _, link in found)}
    versions: list[Path] = [
        translate(split_language(path)[0], language) for language in (ENGLISH, *TRANSLATIONS)
    ]

    return errors + [
        f"{name}:1: no link to {version.name}, the same doc in another language"
        for version in versions
        if version.exists() and version not in linked
    ]


def check_structure(english: Path, translated: Path, root: Path) -> list[str]:
    """
    Compare the structure of a translation with the English doc.

    Args:
        english (Path): The English doc.
        translated (Path): Its translation.
        root (Path): The folder of the project.

    Returns:
        list[str]: The first difference, or nothing: what follows one is out of step anyway.
    """
    pairs = zip_longest(
        structure(english.read_text(encoding="utf-8")),
        structure(translated.read_text(encoding="utf-8")),
        fillvalue=(1, "nothing"),
    )

    for (english_line, expected), (line, actual) in pairs:
        if expected != actual:
            return [
                f"{translated.relative_to(root)}:{line}: {actual}"
                f", but {english.name}:{english_line} has {expected}"
            ]

    return []


def check_versions(path: Path, root: Path) -> list[str]:
    """
    Check that an English doc has its translations, or that a translation follows its English doc.

    Args:
        path (Path): The doc.
        root (Path): The folder of the project.

    Returns:
        list[str]: The errors.
    """
    english, language = split_language(path)
    name: Path = path.relative_to(root)

    if language != ENGLISH:
        if not english.exists():
            return [f"{name}:1: no English version, {english.name}"]

        return check_structure(english, path, root)

    if path.name in ENGLISH_ONLY:
        return []

    missing = [wanted for wanted in TRANSLATIONS if not translate(path, wanted).exists()]

    return [f"{name}:1: no {wanted} version" for wanted in missing]


def check_name(path: Path, root: Path) -> list[str]:
    """
    Check the name of a page in `docs/`. The files at the root have uppercase names.

    Args:
        path (Path): The doc.
        root (Path): The folder of the project.

    Returns:
        list[str]: The error, or nothing.
    """
    if path.parent == root or PAGE_NAME.fullmatch(split_language(path)[0].stem):
        return []

    return [f"{path.relative_to(root)}:1: use lowercase and hyphens in its name"]


def tree_of(text: str) -> dict[str, int]:
    """
    Read the tree of the project.

    Args:
        text (str): The whole page.

    Returns:
        dict[str, int]: The line of each path. The one of a folder ends with a slash.
    """
    found: dict[str, int] = {}
    parents: list[str] = []

    for match in CODE_BLOCK.finditer(text):
        if match.group(1) != "text":
            continue

        first: int = line_at(text, match.start()) + 1

        for number, line in enumerate(match.group(2).splitlines(), first):
            level: int = (len(line) - len(line.lstrip())) // 2
            parents[level:] = [line.split()[0]]
            found["".join(parents)] = number

    return found


def paths_in_git(root: Path) -> set[str]:
    """
    List the files that Git has or would take, and their folders, which end with a slash.

    Args:
        root (Path): The folder of the project.

    Returns:
        set[str]: The paths, from the root.
    """
    command: list[str] = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    output: str = subprocess.run(
        command, cwd=root, check=True, capture_output=True, text=True
    ).stdout
    files: list[Path] = [Path(name) for name in output.split("\0") if (root / name).is_file()]
    folders: set[str] = {f"{folder}/" for file in files for folder in file.parents[:-1]}

    return folders | {str(file) for file in files}


def check_tree(root: Path) -> list[str]:
    """
    Compare the tree of the project, in the three languages, with what is in Git.

    Args:
        root (Path): The folder of the project.

    Returns:
        list[str]: The errors, or nothing if there is no such page.
    """
    english: Path = root / TREE_PAGE

    if not english.exists():
        return []

    real: set[str] = paths_in_git(root)
    wanted: set[str] = {one for one in real if one[-1] == "/" and one.count("/") <= TREE_LEVELS}
    wanted |= tree_of(english.read_text(encoding="utf-8")).keys()
    errors: list[str] = []

    for language in (ENGLISH, *TRANSLATIONS):
        page: Path = translate(english, language)
        tree: dict[str, int] = tree_of(page.read_text(encoding="utf-8")) if page.exists() else {}
        name: Path = page.relative_to(root)
        errors += [f"{name}:{tree[one]}: not in Git: {one}" for one in tree if one not in real]
        errors += [f"{name}:1: not in the tree: {one}" for one in sorted(wanted - tree.keys())]

    return errors


def main(root: Path = ROOT) -> int:
    """
    Check every doc and print the errors.

    Args:
        root (Path): The folder of the project.

    Returns:
        int: 0 when there are no errors, 1 otherwise.
    """
    docs: list[Path] = find_docs(root)
    errors: list[str] = [
        error
        for path in docs
        for check in (check_links, check_versions, check_name)
        for error in check(path, root)
    ] + check_tree(root)

    print("\n".join([*errors, f"{len(errors)} error(s) in {len(docs)} docs."]))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
