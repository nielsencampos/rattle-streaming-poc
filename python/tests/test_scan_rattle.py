"""
Test Scan Rattle

The scan must find a hole, an axiom and a skipped proof, and must not mistake a comment, a quoted
text, a name that ends in `?` or Bazel's output for one. It must also find a function of Rattle
whose comment is missing, or is not of what the function takes and gives. And it passes on the real
`rattle/`.
"""

from pathlib import Path

import pytest

from scan_rattle import main

CLEAN_ANTT = """-- No sorry here, and no axiom: is that a hole? No.
{- Nor here: ?goal -}
lemma : get_elem? xs 0 ≡ none
lemma = refl
name = "?"
"""

CLEAN_RATTLE = """//! Exits with 0. No axiom.
/// Gives the same text.
///
/// Args:
///     text: The text.
///
/// Returns:
///     The text.
fn first<'a>(text: &'a [u8]) -> &'a [u8] {
    text
}
/// Does nothing.
///
/// Returns:
///     0, always.
fn main() -> u8 {
    let text = b"sorry?";
    let quote = b'\\'';
    let letter = 'a';
    0
}
"""

CLEAN_BAZEL = '''"""Says why there is no proved = False here."""

rattle_binary(name = "here", proved = True)  # no axioms
'''


def write(root: Path, name: str, text: str) -> None:
    """
    Write a file under `rattle/` of a project made for the test.

    Args:
        root (Path): The project.
        name (str): The path under `rattle/`.
        text (str): What the file has.
    """
    path = root / "rattle" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_width_counts_characters(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    A line of 100 characters passes, even with symbols of three bytes, and one of 101 fails.

    Args:
        tmp_path (Path): The project made for the test.
        capsys (pytest.CaptureFixture[str]): What the scan prints.
    """
    write(tmp_path, "a/specs/Lib.antt", "x = " + "ℕ" * 96 + "\n")
    write(tmp_path, "a/BUILD.bazel", "#" * 100 + "\n")
    assert main(tmp_path) == 0

    write(tmp_path, "a/src/lib.rt", "fn f() {}\n// " + "≡" * 98 + "\n")
    assert main(tmp_path) == 1
    assert "a/src/lib.rt:2: 101 characters, more than 100" in capsys.readouterr().out


ARGS = "/// Args:\n///     a: One.\n///     b: Two,\n///         in all: both.\n"
GIVES = "/// Returns:\n///     A number.\n"
FAILS = "/// Raises:\n///     Short: If it ends.\n"


@pytest.mark.parametrize(
    "text",
    [
        "/// Checks it.\n#[test]\nfn f() {}\n",
        f"/// It.\n///\n{ARGS}fn f(a: u8, b: u8) {{}}\n",
        f"/// It.\n///\n{ARGS}fn f<'a, F: Fn(u8, u8) -> u8>(mut a: &'a [u8; 2], b: F) {{}}\n",
        f"/// It.\n///\n{ARGS}fn f(\n    &mut self,\n    a: (u8, u8),\n    b: u8,\n);\n",
        f"/// It.\n///\n{ARGS}fn f(&'a self, a: u8, _: u8, b: u8) {{}}\n",
        f"/// It.\n///\n{GIVES}#[partial]\npub(crate) fn f() -> u8 {{ 0 }}\n",
        f"/// It.\n///\n{GIVES}///\n{FAILS}pub fn f() -> Result<u8, Error> {{ Ok(0) }}\n",
        f"/// It.\n///\n{GIVES}///\n{FAILS}fn f() -> io::Result<u8> {{ Ok(0) }}\n",
        "/// It.\n///\n/// Raises:\n///     Nothing.\npub fn f() {}\n",
        "/// It.\n///\n/// Returns:\n///     Nothing. All is closed.\nfn f() {}\n",
        '// fn f(a: u8) is not a function.\nconst A: &str = "\nfn f() {}";\n',
    ],
)
def test_right_comments_pass(text: str, tmp_path: Path) -> None:
    """
    A comment with the blocks that apply to its function passes, however the function is written.

    Args:
        text (str): The function.
        tmp_path (Path): The project made for the test.
    """
    write(tmp_path, "a/src/lib.rt", text)

    assert main(tmp_path) == 0


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("fn f() {}\n", "a/src/lib.rt:1: f has no comment"),
        ("// Not this.\n#[test]\nfn f() {}\n", "a/src/lib.rt:3: f has no comment"),
        ("///\nfn f() {}\n", "f has no comment"),
        ("/// It.\nfn f(a: u8) {}\n", "f takes ['a'], and Args: has []"),
        (f"/// It.\n///\n{ARGS}fn f(a: u8) {{}}\n", "f takes ['a'], and Args: has ['a', 'b']"),
        (f"/// It.\n///\n{ARGS}fn f(b: u8, a: u8) {{}}\n", "f takes ['b', 'a'], and Args: has"),
        (f"/// It.\n///\n{ARGS}fn f(a: u8, c: u8) {{}}\n", "f takes ['a', 'c'], and Args: has"),
        (f"/// It.\n///\n{ARGS}fn f(a: u8, b: u8, c: u8) {{}}\n", "f takes ['a', 'b', 'c'], and"),
        (
            "/// It.\n///\n/// Args:\n///     None.\nfn f(&self) {}\n",
            "f has Args:, and takes nothing",
        ),
        ("/// It.\nfn f() -> u8 { 0 }\n", "f has no Returns:"),
        ("/// It.\n///\n/// Returns:\n///\n/// More.\nfn f() -> u8 { 0 }\n", "f has no Returns:"),
        (f"/// It.\n///\n{GIVES}fn f() {{}}\n", "f has Returns:, which does not apply to it"),
        (f"/// It.\n///\n{GIVES}fn f() -> Result<u8, u8> {{ Ok(0) }}\n", "f has no Raises:"),
        ("/// It.\npub fn f() {}\n", "f has no Raises:"),
        (f"/// It.\n///\n{FAILS}fn f() {{}}\n", "f has Raises:, which does not apply to it"),
    ],
)
def test_wrong_comments_fail(
    text: str, found: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    A comment that is missing, or that is not of what the function takes and gives, fails.

    Args:
        text (str): The function.
        found (str): What the scan must print.
        tmp_path (Path): The project made for the test.
        capsys (pytest.CaptureFixture[str]): What the scan prints.
    """
    write(tmp_path, "a/src/lib.rt", text)

    assert main(tmp_path) == 1
    assert found in capsys.readouterr().out


def test_the_real_folder_passes() -> None:
    """The proofs of the project have nothing forbidden."""
    assert main() == 0


def test_no_file_at_all_fails(tmp_path: Path) -> None:
    """
    With nothing to scan, nothing was checked. Only the folders of Bazel inside `rattle/` are left
    out, and not a project that is in a folder with such a name.

    Args:
        tmp_path (Path): The projects made for the test.
    """
    assert main(tmp_path) == 1

    root = tmp_path / "bazel-work"
    write(root, "bazel-out/x/proofs/Lib.antt", CLEAN_ANTT)
    assert main(root) == 1

    write(root, "a/proofs/Lib.antt", "x = ?y\n")
    assert main(root) == 1

    write(root, "a/proofs/Lib.antt", CLEAN_ANTT)
    assert main(root) == 0


def test_comments_texts_and_names_pass(tmp_path: Path) -> None:
    """
    Words in comments and texts, and a name such as `get_elem?`, are not problems.

    Args:
        tmp_path (Path): The project made for the test.
    """
    write(tmp_path, "a/proofs/Lib.antt", CLEAN_ANTT)
    write(tmp_path, "a/src/main.rt", CLEAN_RATTLE)
    write(tmp_path, "a/BUILD.bazel", CLEAN_BAZEL)
    write(tmp_path, "bazel-out/x/proofs/Lib.antt", "x = ?y\n")

    assert main(tmp_path) == 0


@pytest.mark.parametrize(
    ("name", "text", "found"),
    [
        ("a/proofs/Lib.antt", "x = ?goal\n", "a/proofs/Lib.antt:1: ?goal"),
        ("a/proofs/Lib.antt", "-- fine\nx = rw p ?\n", "a/proofs/Lib.antt:2: ?"),
        ("a/proofs/Lib.antt", "x = f (?h)\n", "a/proofs/Lib.antt:1: ?h"),
        ("a/proofs/Lib.antt", "x = {! e !}\n", "a/proofs/Lib.antt:1: {!"),
        ("a/proofs/Lib.antt", "x = sorry\n", "a/proofs/Lib.antt:1: sorry"),
        ("a/specs/Lib.antt", "axiom x : ⊥\n", "a/specs/Lib.antt:1: axiom"),
        ("a/src/lib.rt", "fn f() { admit }\n", "a/src/lib.rt:1: admit"),
        ("a/BUILD.bazel", 'rattle_library(name = "a", proved = False)\n', "proved = False"),
        ("a/BUILD.bazel", 'rattle_library(axioms = ["Prim.Axiom.lem"])\n', "axioms"),
        ("a/BUILD.bazel", 'rattle_library(unproved = ["m"])\n', "unproved"),
        ("a/BUILD.bazel", "rattle_library(proves_on_build = False)\n", "proves_on_build = False"),
        ("a/BUILD.bazel", "rattle_library(proved = 0)\n", "proved = 0"),
        ("a/BUILD.bazel", "rattle_library(proved = P)\n", "proved = P"),
        ("a/BUILD.bazel", "rattle_library(proves_on_build = None)\n", "proves_on_build = None"),
        ("a/BUILD.bazel", 'rattle_library(proved = "False")\n', "a/BUILD.bazel:1: proved ="),
        ("a/x.rt", "const Q: u8 = b'\"';\nfn f() { admit }\n// \"\n", "a/x.rt:2: admit"),
        ("a/x.rt", "const Q: char = '\"';\nfn f() { sorry }\n// \"\n", "a/x.rt:2: sorry"),
    ],
)
def test_forbidden_things_fail(
    name: str, text: str, found: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    Each forbidden thing fails the scan and is shown with its place.

    Args:
        name (str): The file under `rattle/`.
        text (str): What it has.
        found (str): What the scan must print.
        tmp_path (Path): The project made for the test.
        capsys (pytest.CaptureFixture[str]): What the scan prints.
    """
    write(tmp_path, name, text)

    assert main(tmp_path) == 1
    assert found in capsys.readouterr().out
