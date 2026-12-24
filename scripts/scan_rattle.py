"""
Scan Rattle

Find what a finished proof in `rattle/` may not have: a hole, an axiom, `sorry`, or a proof that is
skipped. A passing `bazel build` already refuses a hole and prints each axiom. This is a second look
that needs no compiler, so the CI on GitHub runs it too. Comments and quoted texts are left out, so
a docstring may say "no axiom".

It also finds a line longer than 100 characters, as in the Python. It counts characters, not bytes,
since a symbol such as `≡` takes three bytes.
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


def problems_in(path: Path, root: Path = ROOT) -> list[str]:
    """
    List each forbidden thing in a file, and each line that is too long.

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
    return forbidden + too_wide


def files_to_scan(folder: Path) -> list[Path]:
    """
    Find the specs, proofs, sources and Bazel files under a folder, without Bazel's own output.

    Args:
        folder (Path): Usually `rattle/`.

    Returns:
        list[Path]: The files, in order.
    """
    paths = {path for name in NAMES for path in folder.rglob(name)}
    return sorted(path for path in paths if not any(p.startswith("bazel-") for p in path.parts))


def main(root: Path = ROOT) -> int:
    """
    Print each problem under `rattle/`.

    Args:
        root (Path): The folder of the project.

    Returns:
        int: 1 if there is any problem, or 0.
    """
    problems = [line for path in files_to_scan(root / "rattle") for line in problems_in(path, root)]
    for line in problems:
        print(line)

    if problems:
        print(
            f"{len(problems)} forbidden in a finished proof, or wider than {WIDTH}.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
