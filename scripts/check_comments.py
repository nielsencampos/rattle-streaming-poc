"""
Check Comments

Find a file, a class or a function of the Python with no docstring, and a function whose blocks are
not the ones of what it takes, gives and fails with, as CLAUDE.md asks. The names in `Args:` are
compared with the ones of the function, and their order too. `scan_rattle.py` does the same for
`rattle/`.

A test that receives a fixture takes an argument like any other. `Raises:` has to be there if the
function itself has a `raise`, but not if it only calls something that fails: this cannot see that.
Whether a sentence is true, only who reads it knows. The functions of the shell scripts and of the
site are not looked at.
"""

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from doc_files import ROOT

type Function = ast.FunctionDef | ast.AsyncFunctionDef

FOLDERS: Final = ("python", "scripts")
# The title of a block, and the lines that it has. A title with nothing under it is no block.
BLOCK: Final = re.compile(r"^(Args|Returns|Yields|Raises):\n((?: {4}.*(?:\n|\Z))+)", re.MULTILINE)
# The first line of an argument, and not the ones that go on with it.
ARGUMENT: Final = re.compile(r"^ {4}(\*{0,2}\w+)(?: \(.+\))?: \S", re.MULTILINE)


def names_of(function: Function) -> list[str]:
    """
    List what a function takes.

    Args:
        function (Function): The function.

    Returns:
        list[str]: The names, in order and with their stars, but for `self`, `cls` and the ones that
            are only `_`, which is how Python writes that there is no name.
    """
    takes = function.args
    names = [one.arg for one in (*takes.posonlyargs, *takes.args)]
    names += [f"*{takes.vararg.arg}"] if takes.vararg else []
    names += [one.arg for one in takes.kwonlyargs]
    names += [f"**{takes.kwarg.arg}"] if takes.kwarg else []
    return [name for name in names if name not in ("self", "cls") and name.strip("*_")]


def parts_of(function: Function) -> Iterator[ast.AST]:
    """
    Go through the body of a function, but not of the functions inside it, nor of what a test
    expects to fail, where a `raise` does not leave the function.

    Args:
        function (Function): The function.

    Yields:
        ast.AST: The next part of the body.
    """
    left: list[ast.AST] = list(function.body)
    while left:
        one = left.pop()
        expects = isinstance(one, ast.With) and any(
            "pytest.raises" in ast.unparse(item) for item in one.items
        )
        inside = isinstance(one, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef)
        if not expects and not inside:
            yield one
            left += ast.iter_child_nodes(one)


def wrong_blocks(function: Function, comment: str) -> list[str]:
    """
    Compare the comment of a function with what it takes, gives and fails with.

    Args:
        function (Function): The function.
        comment (str): Its docstring.

    Returns:
        list[str]: What is wrong, in words.
    """
    blocks, names = dict(BLOCK.findall(comment)), names_of(function)
    said = ARGUMENT.findall(blocks.get("Args", ""))
    problems = []
    if said != names:
        problems.append(f"takes {names}, and Args: has {said}")
    elif "Args" in blocks and not names:
        problems.append("has Args:, and takes nothing")

    parts = list(parts_of(function))
    yields = any(isinstance(one, ast.Yield | ast.YieldFrom) for one in parts)
    gives = function.returns is not None and ast.unparse(function.returns) != "None"
    for title, applies in (("Returns", gives and not yields), ("Yields", yields)):
        if applies and title not in blocks:
            problems.append(f"has no {title}:")
        if title in blocks and not applies:
            problems.append(f"has {title}:, which does not apply to it")
    if any(isinstance(one, ast.Raise) for one in parts) and "Raises" not in blocks:
        problems.append("has no Raises:")
    return problems


def problems_in(path: Path) -> list[str]:
    """
    List what is wrong with the comments of a file.

    Args:
        path (Path): A Python file.

    Returns:
        list[str]: One line each, as `line: what`.
    """
    found: list[tuple[int, str]] = []
    for one in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(one, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        line, name = (1, "the file") if isinstance(one, ast.Module) else (one.lineno, one.name)
        comment = ast.get_docstring(one)
        if not comment:
            problems = ["has no comment"]
        elif isinstance(one, ast.FunctionDef | ast.AsyncFunctionDef):
            problems = wrong_blocks(one, comment)
        else:
            problems = []
        found += [(line, f"{name} {problem}") for problem in problems]
    return [f"{line}: {what}" for line, what in sorted(found)]


def main(root: Path = ROOT) -> int:
    """
    Print each wrong comment of `python/` and `scripts/`.

    Args:
        root (Path): The folder of the project.

    Returns:
        int: 1 if there is any, or if there is no file, or 0.
    """
    files = [
        path
        for folder in FOLDERS
        for path in sorted((root / folder).rglob("*.py"))
        # Such as .venv, which has the packages of others.
        if not any(part.startswith(".") for part in path.relative_to(root).parts)
    ]
    problems = [f"{path.relative_to(root)}:{one}" for path in files for one in problems_in(path)]
    print("\n".join([*problems, f"{len(problems)} wrong comments in {len(files)} files."]))
    return 1 if problems or not files else 0


if __name__ == "__main__":
    sys.exit(main())
