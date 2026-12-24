"""
Test Scan Rattle

The scan must find a hole, an axiom and a skipped proof, and must not mistake a comment, a quoted
text, a name that ends in `?` or Bazel's output for one. It also passes on the real `rattle/`.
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
fn first<'a>(text: &'a [u8]) -> &'a [u8] {
    text
}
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


def test_the_real_folder_passes() -> None:
    """The proofs of the project have nothing forbidden."""
    assert main() == 0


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
