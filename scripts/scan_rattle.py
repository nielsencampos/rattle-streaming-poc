"""
Scan Rattle

Find what a finished proof in `rattle/` may not have: a hole, an axiom, `sorry`, or a proof that is
skipped. A passing `bazel build` already refuses a hole and prints each axiom. This is a second look
that needs no compiler, so the CI on GitHub runs it too. Comments and quoted texts are left out, so
a docstring may say "no axiom".

It also finds a line longer than 100 characters, as in the Python. It counts characters, not bytes,
since a symbol such as `≡` takes three bytes.

And it finds a function of a `.rt` file with no `///`, or whose blocks are not the ones of what it
takes, gives and fails with, as CLAUDE.md asks. Whether a sentence is true, only who reads it knows.
"""

import re
import sys
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent

WORDS: Final = re.compile(r"\b(sorry|admit|axiom|axioms|postulate|unproved)\b")
HOLE: Final = re.compile(r"(?:^|(?<=[\s(\[,=]))\?(?:[A-Za-z_][\w-]*)?(?=$|[\s)\],])|\{!")
# Anything but True, even a text, which the scan has turned into spaces.
SKIPPED: Final = re.compile(r"\b(?:proved|proves_on_build)\s*=(?!\s*True\b)\s*\S*")

ANTT_TEXT: Final = re.compile(r'\{-.*?-\}|--[^\n]*|"(?:\\.|[^"\\\n])*"', re.DOTALL)
# A character, such as b'"' or '\'', closes right after one character or escape. A lifetime, such
# as 'a, does not close, so it stays code.
RATTLE_TEXT: Final = re.compile(
    r'/\*.*?\*/|//[^\n]*|b?"(?:\\.|[^"\\])*"'
    r"|b?'(?:\\(?:u\{[0-9A-Fa-f]+\}|x[0-9A-Fa-f]{2}|.)|[^'\\\n])'",
    re.DOTALL,
)
BAZEL_TEXT: Final = re.compile(r'"""(?:.|\n)*?"""|#[^\n]*|"(?:\\.|[^"\\\n])*"')
FUNCTION: Final = re.compile(
    r"^[ \t]*(pub(?:\([^)]*\))?[ \t]+)?(?:(?:const|unsafe)[ \t]+)*fn[ \t]+(\w+)", re.MULTILINE
)
# The title of a block, and the lines that it has. A title with nothing under it is no block.
BLOCK: Final = re.compile(r"^(Args|Returns|Raises):\n((?: {4}.*(?:\n|\Z))+)", re.MULTILINE)
# The first line of an argument, and not the ones that go on with it.
ARGUMENT: Final = re.compile(r"^ {4}(\w+): \S", re.MULTILINE)
SELF: Final = re.compile(r"(?:&\s*(?:'\w+\s+)?)?(?:mut\s+)?self\b")
WIDTH: Final = 100
NAMES: Final = ("*.antt", "*.rt", "BUILD.bazel", "*.bzl", "MODULE.bazel", ".bazelrc")


def blank(pattern: re.Pattern[str], text: str) -> str:
    """
    Replace what the pattern matches with spaces, keeping the new lines, so line numbers stay.

    Args:
        pattern (re.Pattern[str]): What to leave out, such as comments.
        text (str): The text of a file.

    Returns:
        str: The text, with only the code left.
    """
    return pattern.sub(lambda found: re.sub(r"[^\n]", " ", found.group()), text)


def closing(code: str, start: int) -> int:
    """
    Find where a bracket closes.

    Args:
        code (str): The code, with no comment, no text and no arrow, which has a `>`.
        start (int): The place of the bracket that opens.

    Returns:
        int: The place of the one that closes it, or the end of the code.
    """
    depth = 0
    for place in range(start, len(code)):
        depth += (code[place] in "([{<") - (code[place] in ")]}>")
        if depth == 0:
            return place
    return len(code)


def signature(code: str, after_name: int) -> tuple[list[str], str]:
    """
    Read what a function takes and gives.

    Args:
        code (str): The code of the file, with no comment and no text.
        after_name (int): The place after the name of the function.

    Returns:
        tuple[list[str], str]: The names of its arguments, in order, but for `self` and the ones
            with no name, and the type that it gives, or an empty text.
    """
    code = code.replace("->", "→ ").replace("=>", "  ")
    start = after_name
    if code.startswith("<", start):
        start = closing(code, start) + 1
    end = closing(code, start)

    pieces, place = [""], start + 1
    while place < end:
        stop = closing(code, place) if code[place] in "([{<" else place
        if code[place] == ",":
            pieces.append("")
        else:
            pieces[-1] += code[place : stop + 1]
        place = stop + 1

    names = []
    for piece in pieces:
        name = re.sub(r"^(?:mut|ghost)\s+", "", piece.strip()).split(":")[0].strip()
        if name and name != "_" and not SELF.match(piece.strip()):
            names.append(name)

    gives = re.match(r"\s*→\s*(\S+)", code[end + 1 :])
    return names, gives[1] if gives else ""


def comment_above(lines: list[str], number: int) -> str:
    """
    Read the `///` of a function, which is above its attributes.

    Args:
        lines (list[str]): The lines of the file.
        number (int): The place of the line of the function, from 0 on.

    Returns:
        str: The text, without the slashes, or an empty one.
    """
    comment: list[str] = []
    while number and lines[number - 1].strip().startswith(("///", "#[")):
        number -= 1
        line = lines[number].strip()
        if line.startswith("///"):
            comment.insert(0, line[3:].removeprefix(" "))
    return "\n".join(comment)


def wrong_comment(comment: str, names: list[str], gives: str, public: bool) -> list[str]:
    """
    Compare the comment of a function with what it takes and gives.

    Args:
        comment (str): The text of its `///`.
        names (list[str]): The names of its arguments, in order.
        gives (str): The type that it gives, or an empty text.
        public (bool): Whether it is `pub`, and so has to say it also if it cannot fail.

    Returns:
        list[str]: What is wrong, in words.
    """
    if not comment.strip():
        return ["has no comment"]

    blocks = dict(BLOCK.findall(comment))
    said = ARGUMENT.findall(blocks.get("Args", ""))
    problems = []
    if said != names:
        problems.append(f"takes {names}, and Args: has {said}")
    elif "Args" in blocks and not names:
        problems.append("has Args:, and takes nothing")

    fails = bool(re.match(r"(?:\w+::)*Result\b", gives))
    for title, applies in (("Returns", bool(gives)), ("Raises", fails or public)):
        if applies and title not in blocks:
            problems.append(f"has no {title}:")
        # "Nothing" may still say more, such as what is true after the function comes back.
        if title in blocks and not applies and not blocks[title].strip().startswith("Nothing"):
            problems.append(f"has {title}:, which does not apply to it")
    return problems


def comments_in(text: str, code: str) -> list[tuple[int, str]]:
    """
    List each function of a Rattle source with a wrong comment, or with none.

    Args:
        text (str): The text of the file.
        code (str): The same, with only the code left.

    Returns:
        list[tuple[int, str]]: The line of each one, and what is wrong.
    """
    lines = text.splitlines()
    found = []
    for function in FUNCTION.finditer(code):
        number = code.count("\n", 0, function.start(2))
        names, gives = signature(code, function.end())
        public = (function[1] or "").strip() == "pub"
        found += [
            (number + 1, f"{function[2]} {problem}")
            for problem in wrong_comment(comment_above(lines, number), names, gives, public)
        ]
    return found


def problems_in(path: Path, root: Path = ROOT) -> list[str]:
    """
    List each forbidden thing in a file, each line that is too long and each wrong comment.

    Args:
        path (Path): A spec, a proof, a Rattle source or a Bazel file.
        root (Path): The folder that the places are relative to.

    Returns:
        list[str]: One line each, as `path:line: what`.
    """
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".antt":
        code, checks = blank(ANTT_TEXT, text), [WORDS, HOLE]
    elif path.suffix == ".rt":
        code, checks = blank(RATTLE_TEXT, text), [WORDS]
    else:
        code, checks = blank(BAZEL_TEXT, text), [WORDS, SKIPPED]

    place = path.relative_to(root)
    forbidden = [
        f"{place}:{number}: {match.group().strip()}"
        for number, line in enumerate(code.splitlines(), start=1)
        for check in checks
        for match in check.finditer(line)
    ]
    too_wide = [
        f"{place}:{number}: {len(line)} characters, more than {WIDTH}"
        for number, line in enumerate(text.splitlines(), start=1)
        if len(line) > WIDTH
    ]
    comments = comments_in(text, code) if path.suffix == ".rt" else []
    return forbidden + too_wide + [f"{place}:{number}: {what}" for number, what in comments]


def files_to_scan(folder: Path) -> list[Path]:
    """
    Find the specs, proofs, sources and Bazel files under a folder, without Bazel's own output.

    Args:
        folder (Path): Usually `rattle/`.

    Returns:
        list[Path]: The files, in order.
    """
    paths = {path for name in NAMES for path in folder.rglob(name)}
    return sorted(
        path
        for path in paths
        if not any(part.startswith("bazel-") for part in path.relative_to(folder).parts)
    )


def main(root: Path = ROOT) -> int:
    """
    Print each problem under `rattle/`.

    Args:
        root (Path): The folder of the project.

    Returns:
        int: 1 if there is any problem, or no file at all, or 0.
    """
    paths = files_to_scan(root / "rattle")
    if not paths:
        print("no file of Rattle to scan", file=sys.stderr)
        return 1

    problems = [line for path in paths for line in problems_in(path, root)]
    for line in problems:
        print(line)

    if problems:
        print(
            f"{len(problems)} forbidden in a finished proof, wider than {WIDTH}, "
            "or with a wrong comment.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
