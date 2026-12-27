"""
Test Check Comments

The check must find a file, a class or a function with no docstring, and a block that is missing,
that does not apply, or that has other names than the function, or the same in another order. It
also passes on the real Python of the project.
"""

from pathlib import Path

import pytest

from check_comments import main

ARGS = "    Args:\n        a (int): One.\n        b: Two,\n            in all: both.\n"
RETURNS = "    Returns:\n        int: A number.\n"
YIELDS = "    Yields:\n        int: A number.\n"
RAISES = "    Raises:\n        ValueError: If it ends.\n"


def run(root: Path, text: str) -> int:
    """
    Check a project that has one file.

    Args:
        root (Path): Where to make the project.
        text (str): What the file has.

    Returns:
        int: The exit code of the check.
    """
    path = root / "python" / "one.py"
    path.parent.mkdir()
    path.write_text(text, encoding="utf-8")
    return main(root)


def function(head: str, blocks: str, body: str = "    pass\n") -> str:
    """
    Write a file with one function.

    Args:
        head (str): Its name, what it takes and what it gives.
        blocks (str): What its docstring has after the first sentence.
        body (str): Its code.

    Returns:
        str: The file.
    """
    return f'"""One file."""\ndef {head}:\n    """\n    One.\n\n{blocks}    """\n{body}'


@pytest.mark.parametrize(
    "text",
    [
        function("f()", ""),
        function("f(a: int, b: int) -> None", ARGS),
        function("f(a: int, /, *, b: int = 0)", ARGS),
        function("f(self, a: int, _: int, b: int, *__: int)", ARGS),
        function("f(cls, *a: int, **b: int)", ARGS.replace("a (", "*a (").replace("b:", "**b:")),
        function("f(a, b) -> int", f"{ARGS}\n{RETURNS}\n{RAISES}", "    raise ValueError\n"),
        function("f() -> Iterator[int]", YIELDS, "    yield 1\n"),
        # What it calls may fail, and who writes the comment knows it.
        function("f()", RAISES, "    g()\n"),
        # This does not leave the function.
        function("f()", "", "    with pytest.raises(ValueError):\n        raise ValueError\n"),
        # What an inner function does is not of this one.
        function("f()", "", '    def g():\n        """\n        Two.\n\n'
                 '        Raises:\n            ValueError: Always.\n        """\n'
                 "        raise ValueError\n"),
    ],
)  # fmt: skip
def test_right_comments_pass(text: str, tmp_path: Path) -> None:
    """
    A comment with the blocks that apply to its function passes.

    Args:
        text (str): The file.
        tmp_path (Path): The project made for the test.
    """
    assert run(tmp_path, text) == 0


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("x = 1\n", "1: the file has no comment"),
        ('"""One."""\nclass A:\n    pass\n', "2: A has no comment"),
        ('"""One."""\ndef f():\n    pass\n', "2: f has no comment"),
        ('"""One."""\nasync def f():\n    pass\n', "2: f has no comment"),
        # Inside another one too.
        (function("f()", "", "    def g():\n        pass\n"), "7: g has no comment"),
        (function("f(a)", ""), "f takes ['a'], and Args: has []"),
        (function("f(a, b, c)", ARGS), "f takes ['a', 'b', 'c'], and Args: has ['a', 'b']"),
        (function("f(a)", ARGS), "f takes ['a'], and Args: has ['a', 'b']"),
        (function("f(a, c)", ARGS), "f takes ['a', 'c'], and Args: has ['a', 'b']"),
        (function("f(b, a)", ARGS), "f takes ['b', 'a'], and Args: has ['a', 'b']"),
        (function("f(a, *b)", ARGS), "f takes ['a', '*b'], and Args: has ['a', 'b']"),
        # A name that starts with `_` is a name.
        (function("f(a, _b)", ARGS), "f takes ['a', '_b'], and Args: has ['a', 'b']"),
        (function("f(a)", "    Args:\n        a:\n"), "f takes ['a'], and Args: has []"),
        (function("f(self)", "    Args:\n        None.\n"), "f has Args:, and takes nothing"),
        (function("f() -> int", ""), "f has no Returns:"),
        (function("f() -> int", "    Returns:\n\n    More.\n"), "f has no Returns:"),
        (function("f() -> None", RETURNS), "f has Returns:, which does not apply to it"),
        (function("f() -> Iterator[int]", "", "    yield 1\n"), "f has no Yields:"),
        (function("f() -> int", f"{RETURNS}\n{YIELDS}"), "f has Yields:, which does not apply"),
        (function("f()", "", "    if x:\n        raise ValueError\n"), "f has no Raises:"),
    ],
)
def test_wrong_comments_fail(
    text: str, found: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A comment that is missing, or that is not of what the function takes and gives, fails.

    Args:
        text (str): The file.
        found (str): What the check must print.
        tmp_path (Path): The project made for the test.
        capsys (pytest.CaptureFixture[str]): What the check prints.
    """
    assert run(tmp_path, text) == 1
    out = capsys.readouterr().out
    assert found in out
    assert "\n1 wrong comments in 1 files." in out


def test_only_the_files_of_the_project(tmp_path: Path) -> None:
    """
    The packages of others, in `.venv`, are left out. With no file at all, nothing was checked, and
    that fails.

    Args:
        tmp_path (Path): The project made for the test.
    """
    other = tmp_path / "python" / ".venv" / "other.py"
    other.parent.mkdir(parents=True)
    other.write_text("x = 1\n", encoding="utf-8")
    assert main(tmp_path) == 1

    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "one.py").write_text('"""One file."""\n', encoding="utf-8")
    assert main(tmp_path) == 0


def test_the_real_python_passes() -> None:
    """The Python of the project has no wrong comment."""
    assert main() == 0
