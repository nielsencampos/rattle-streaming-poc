"""
Tests of `scripts/check_site.py`, each one on a small site made for it. The ones about diagrams open
a real browser. The CI also runs the script on the real site.
"""

import threading
from pathlib import Path

import pytest

import check_site

HOME = """
<link rel="canonical" href="https://owner.github.io/project/">
<h2 id="início">Start</h2>
"""
DIAGRAM = '<pre class="mermaid">flowchart</pre>'
# What Mermaid does to a diagram that it can draw.
DRAWS_IT = """
<script>
  const diagram = document.querySelector('pre.mermaid');
  diagram.innerHTML = '<svg></svg>';
  diagram.dataset.processed = 'true';
</script>
"""


def write_site(folder: Path, body: str) -> Path:
    """
    Write a site of two pages and one image, under the base path `/project/`.

    Args:
        folder (Path): Where to write it.
        body (str): What the second page has.

    Returns:
        Path: The folder.
    """
    (folder / "journal/page").mkdir(parents=True)
    (folder / "index.html").write_text(HOME, encoding="utf-8")
    (folder / "journal/page/index.html").write_text(f'<h2 id="here"></h2>{body}', encoding="utf-8")
    (folder / "logo.png").write_bytes(b"")

    return folder


@pytest.mark.parametrize(
    "body",
    [
        '<a href="/project/">home</a>',
        '<a href="/project/#in%C3%ADcio">an anchor of another page</a>',
        '<a href="#here">an anchor of this page</a>',
        '<a href="../../">relative</a>',
        '<img src="/project/logo.png">',
        '<a href="https://example.com/nowhere">outside: not checked</a>',
    ],
)
def test_good_links_pass(tmp_path: Path, body: str) -> None:
    """
    What leads to something is no error.

    Args:
        tmp_path (Path): Where the site is written.
        body (str): What one of its pages has.
    """
    site = write_site(tmp_path, body)

    assert check_site.check_links(site, check_site.read_pages(site)) == []


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ('<a href="/project/gone/">x</a>', "broken link: /project/gone/"),
        ('<a href="/journal/page/">no base path</a>', "broken link: /journal/page/"),
        ('<a href="#gone">x</a>', "no such heading: #gone"),
        ('<a href="/project/#gone">x</a>', "no such heading: /project/#gone"),
        ('<img src="/project/gone.png">', "broken link: /project/gone.png"),
    ],
)
def test_bad_links_are_found(tmp_path: Path, body: str, error: str) -> None:
    """
    What leads nowhere is an error, with the page that has it.

    Args:
        tmp_path (Path): Where the site is written.
        body (str): What one of its pages has.
        error (str): What the check has to say of it.
    """
    site = write_site(tmp_path, body)

    assert check_site.check_links(site, check_site.read_pages(site)) == [
        f"journal/page/index.html: {error}"
    ]


@pytest.mark.parametrize(
    ("script", "errors"),
    [
        (DRAWS_IT, []),
        ("", ["a diagram was not drawn"]),
        (
            DRAWS_IT.replace("<svg>", '<svg aria-roledescription="error">'),
            ["a diagram has an error"],
        ),
        (f"{DRAWS_IT}<script>throw new Error('broken')</script>", ["broken"]),
    ],
)
def test_diagrams_are_seen_in_a_browser(tmp_path: Path, script: str, errors: list[str]) -> None:
    """
    A diagram that is not drawn, or is drawn as an error, does not pass.

    Args:
        tmp_path (Path): Where the site is written.
        script (str): What the page does with the diagram.
        errors (list[str]): What the check has to say of it.
    """
    site = write_site(tmp_path, DIAGRAM + script)
    count, found = check_site.check_diagrams(site, check_site.read_pages(site), timeout=2_000)

    assert count == 1
    assert found == [f"journal/page/index.html: {error}" for error in errors]


def test_the_server_stops_after_an_error(tmp_path: Path) -> None:
    """
    If the browser breaks, no thread stays to watch a file number that is of another file now.

    Args:
        tmp_path (Path): The folder that is served.
    """
    before = set(threading.enumerate())

    with pytest.raises(RuntimeError), check_site.serve(tmp_path, "/project/"):
        (server,) = set(threading.enumerate()) - before
        raise RuntimeError("no browser")

    server.join(5)
    assert not server.is_alive()


def test_main_says_what_is_wrong(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    The check fails with no site and with no diagram, and passes on a good site.

    Args:
        tmp_path (Path): Where the site is written.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    assert check_site.main(tmp_path) == 1

    site = write_site(tmp_path, "")
    assert check_site.main(site) == 1
    assert "no diagram found" in capsys.readouterr().out

    (site / "index.html").write_text(HOME + DIAGRAM + DRAWS_IT, encoding="utf-8")
    assert check_site.main(site) == 0
