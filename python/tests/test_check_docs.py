"""
Tests of `scripts/check_docs.py`, each one on a small project made for it.
"""

import subprocess
from pathlib import Path

import pytest

import check_docs

NAMES = ("page.md", "page.pt-BR.md", "page.es-419.md")


def write_page(root: Path, body: str = "", **bodies: str) -> None:
    """
    Write a page in the three languages, each version with links to the others.

    Args:
        root (Path): The folder of the project.
        body (str): What every version has after its title.
        **bodies (str): A different body for `en`, `pt` or `es`.
    """
    (root / "docs").mkdir(exist_ok=True)
    nav = " · ".join(f"[{name}]({name})" for name in NAMES)

    for language, name in zip(("en", "pt", "es"), NAMES, strict=True):
        text = f"# Page\n\n{nav}\n\n{bodies.get(language, body)}\n"
        (root / "docs" / name).write_text(text, encoding="utf-8")


def errors_of(root: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """
    Run the check, which has to fail.

    Args:
        root (Path): The folder of the project.
        capsys (pytest.CaptureFixture[str]): What captures the output.

    Returns:
        str: What it printed.
    """
    assert check_docs.main(root) == 1

    return capsys.readouterr().out


def test_good_docs_pass(tmp_path: Path) -> None:
    """
    Links, anchors, tables and code that are right in the three languages give no error.

    Args:
        tmp_path (Path): Where the docs are written.
    """
    body = (
        "## Same title\n\n## Same title\n\n[up](#same-title-1) [out](https://example.com)\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n```sql\nSELECT 1;\n```\n\n`[code](nowhere.md)`"
    )
    write_page(tmp_path, body)
    (tmp_path / "CLAUDE.md").write_text("# Rules\n\n[page](docs/page.md)\n", encoding="utf-8")

    assert check_docs.main(tmp_path) == 0


@pytest.mark.parametrize(
    ("link", "error"),
    [
        ("[a](nowhere.md)", "docs/page.md:5: broken link: nowhere.md"),
        ('[a](nowhere.md "title")', "broken link: nowhere.md"),
        ("[a]: nowhere.md", "broken link: nowhere.md"),
        ('<img src="nowhere.png">', "broken link: nowhere.png"),
        ("[a](../../outside.md)", "broken link: ../../outside.md"),
        ("[a](#nothing)", "no such heading: #nothing"),
        ("[a](../docs#nothing)", "no such heading: ../docs#nothing"),
    ],
)
def test_wrong_link(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], link: str, error: str
) -> None:
    """
    A link to a missing file, to a file outside the project or to a missing heading is an error.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
        link (str): What the page has.
        error (str): A part of what the check has to say.
    """
    write_page(tmp_path, link)

    assert error in errors_of(tmp_path, capsys)


def test_link_to_another_language(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A translation has to link to the page in its own language.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write_page(tmp_path)

    for name in ("other.md", "other.pt-BR.md", "other.es-419.md"):
        (tmp_path / "docs" / name).write_text("[page](page.md)\n", encoding="utf-8")

    assert "other.pt-BR.md:1: links to page.md instead of page.pt-BR.md" in errors_of(
        tmp_path, capsys
    )


@pytest.mark.parametrize(
    ("english", "translated"),
    [
        ("## Two", "### Two"),
        ("## Two", ""),
        ("|a|\n|---|\n|1|\n|2|", "|a|\n|---|\n|1|"),
        ("|a|b|\n|---|---|", "|a|\n|---|"),
        ("```sql\nSELECT 1;\n```", "```sql\nSELECT 2;\n```"),
        ("```text\none\n```", "```mermaid\none\n```"),
    ],
)
def test_different_structure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], english: str, translated: str
) -> None:
    """
    A translation with another heading, table or code is an error.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
        english (str): What the page in English has.
        translated (str): What the one in Portuguese has. The one in Spanish is as the English one.
    """
    write_page(tmp_path, english, pt=translated)
    output = errors_of(tmp_path, capsys)

    assert "docs/page.pt-BR.md" in output
    assert ", but page.md:" in output
    assert "page.es-419.md" not in output


def test_code_in_any_language_ends(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    What comes after a block of code is still checked, whatever the name of its language.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write_page(tmp_path, "```c++ title\nint a;\n```\n\n[link](nowhere.md)")

    assert "docs/page.md:9: broken link: nowhere.md" in errors_of(tmp_path, capsys)


def test_different_line_of_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    The error shows only the first line of code that is different.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write_page(tmp_path, "```sql\nA;\nB;\nC;\n```", es="```sql\nA;\nX;\nC;\n```")

    assert "docs/page.es-419.md:7: code 'X;', but page.md:7 has code 'B;'" in errors_of(
        tmp_path, capsys
    )


def test_text_blocks_are_translated(tmp_path: Path) -> None:
    """
    The words of a `text` block may change with the language.

    Args:
        tmp_path (Path): Where the docs are written.
    """
    write_page(tmp_path, en="```text\none\n```", pt="```text\num\n```", es="```text\nuno\n```")

    assert check_docs.main(tmp_path) == 0


def test_missing_versions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A doc without its translations, a translation without its English and a missing link are errors.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    (tmp_path / "README.md").write_text("# One\n", encoding="utf-8")
    (tmp_path / "README.pt-BR.md").write_text("# Um\n", encoding="utf-8")
    (tmp_path / "ALONE.es-419.md").write_text("# Solo\n", encoding="utf-8")
    output = errors_of(tmp_path, capsys)

    assert "README.md:1: no es-419 version" in output
    assert "README.md:1: no link to README.pt-BR.md" in output
    assert "ALONE.es-419.md:1: no English version, ALONE.md" in output


def test_name_of_a_page(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A page of `docs/` with uppercase or underscores in its name is an error.

    Args:
        tmp_path (Path): Where the docs are written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "My_Page.md").write_text("# Page\n", encoding="utf-8")

    assert "docs/My_Page.md:1: use lowercase and hyphens" in errors_of(tmp_path, capsys)


def write_tree(root: Path, tree: str, **trees: str) -> None:
    """
    Make a project in Git, with a tree of its folders in the page of the architecture.

    Args:
        root (Path): The folder of the project.
        tree (str): The tree of the three languages.
        **trees (str): A different one for `en`, `pt` or `es`.
    """
    for file in ("src/deep/deeper/code.py", "ignored/built.txt", "docs/page.md"):
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        (root / file).touch()

    (root / ".gitignore").write_text("ignored/\n", encoding="utf-8")
    (root / "docs" / "page.md").unlink()
    subprocess.run(["git", "init", "--quiet"], cwd=root, check=True)
    names = [name.replace("page", "architecture") for name in NAMES]
    nav = " · ".join(f"[{name}]({name})" for name in names)

    for language, name in zip(("en", "pt", "es"), names, strict=True):
        text = f"# Page\n\n{nav}\n\n```text\n{trees.get(language, tree)}```\n"
        (root / "docs" / name).write_text(text, encoding="utf-8")


GOOD_TREE = "docs/  the texts\nsrc/  the code\n  deep/  more\n    deeper/\n      code.py  a file\n"


def test_a_right_tree(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A folder of the third level may be there or not, and so may a file. An ignored one is not asked.

    Args:
        tmp_path (Path): Where the project is made.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write_tree(tmp_path, GOOD_TREE)
    assert check_docs.main(tmp_path) == 0, capsys.readouterr().out

    write_tree(tmp_path, "docs/\nsrc/\n  deep/\n")
    assert check_docs.main(tmp_path) == 0, capsys.readouterr().out


@pytest.mark.parametrize(
    ("tree", "error"),
    [
        ("docs/\nsrc/\n", "docs/architecture.md:1: not in the tree: src/deep/"),
        ("src/\n  deep/\n", "docs/architecture.md:1: not in the tree: docs/"),
        ("", "docs/architecture.md:1: not in the tree: docs/"),
        (GOOD_TREE + "gone/\n", "docs/architecture.md:11: not in Git: gone/"),
        (GOOD_TREE + "ignored/\n", "docs/architecture.md:11: not in Git: ignored/"),
        ("docs/\nsrc/\n  deep/\n  code.py\n", "docs/architecture.md:9: not in Git: src/code.py"),
        ("docs/\nsrc\n  deep/\n", "docs/architecture.md:7: not in Git: src"),
    ],
)
def test_a_wrong_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], tree: str, error: str
) -> None:
    """
    A folder that is missing in the tree is an error, and so is something that is not in Git.

    Args:
        tmp_path (Path): Where the project is made.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
        tree (str): The tree of the page.
        error (str): A part of what the check has to say.
    """
    write_tree(tmp_path, tree)

    assert error in errors_of(tmp_path, capsys)


def test_a_tree_in_another_language(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A translation has all that the English tree has, also the files.

    Args:
        tmp_path (Path): Where the project is made.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    write_tree(tmp_path, GOOD_TREE, pt="docs/\nsrc/\n  deep/\n    deeper/\n")
    output = errors_of(tmp_path, capsys)

    assert "architecture.pt-BR.md:1: not in the tree: src/deep/deeper/code.py" in output
    assert "es-419" not in output
