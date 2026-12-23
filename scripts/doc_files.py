"""
Doc Files

Which docs the project has and which language each one is in, by its name: `README.md` is English,
`README.pt-BR.md` is Brazilian Portuguese and `README.es-419.md` is Latin American Spanish.
"""

from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parent.parent
ENGLISH: Final[str] = "en-US"
TRANSLATIONS: Final[tuple[str, ...]] = ("pt-BR", "es-419")


def find_docs(root: Path) -> list[Path]:
    """
    Find every Markdown doc at the root, under `docs/` and in `site/`, which has the home page.

    Args:
        root (Path): The folder of the project.

    Returns:
        list[Path]: The docs, in order.
    """
    return sorted({*root.glob("*.md"), *root.glob("docs/**/*.md"), *root.glob("site/*.md")})


def split_language(path: Path) -> tuple[Path, str]:
    """
    Split a doc's path into its English version and its language.

    Args:
        path (Path): The doc, such as `README.pt-BR.md`.

    Returns:
        tuple[Path, str]: The English doc, such as `README.md`, and the language.
    """
    for language in TRANSLATIONS:
        if path.name.endswith(f".{language}.md"):
            return path.with_name(path.name.removesuffix(f".{language}.md") + ".md"), language

    return path, ENGLISH


def translate(english: Path, language: str) -> Path:
    """
    Give the path of a doc in a language.

    Args:
        english (Path): The English doc.
        language (str): The language.

    Returns:
        Path: The path, whether the file exists or not.
    """
    if language == ENGLISH:
        return english

    return english.with_name(f"{english.stem}.{language}.md")
