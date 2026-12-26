"""
Check Site

Checks the site that `npm run build` left in `site/dist`, as a visitor gets it:

- every link, image and anchor between its pages leads to something, with the base path of GitHub
  Pages (`site/prepare.mjs` checks what leads to the code on GitHub, while it builds);
- every Mermaid diagram is drawn, in a real browser.

It needs the Chromium of Playwright. In `python/`:

    uv run playwright install --only-shell chromium
    uv run python ../scripts/check_site.py
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from typing import Final
from urllib.parse import unquote, urljoin, urlsplit

from playwright.sync_api import Browser, Error, sync_playwright

from doc_files import ROOT

DIST: Final[Path] = ROOT / "site" / "dist"
HOST: Final[str] = "http://site.invalid"
DIAGRAM: Final[str] = '<pre class="mermaid"'
DRAWN: Final[str] = (
    "count => document.querySelectorAll('pre.mermaid[data-processed] > svg').length === count"
)
DRAW_TIMEOUT: Final[int] = 30_000  # milliseconds


class PageParser(HTMLParser):
    """
    Collects what a page links to and the anchors that it has.
    """

    def __init__(self) -> None:
        """
        Start with nothing collected.
        """
        super().__init__()
        self.links: list[str] = []
        self.anchors: set[str] = set()
        self.canonical: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """
        Keep the links and the id of a tag.

        Args:
            tag (str): The name of the tag.
            attrs (list[tuple[str, str | None]]): Its attributes.
        """
        values: dict[str, str] = {name: value or "" for name, value in attrs}

        if "id" in values:
            self.anchors.add(values["id"])

        if tag == "link" and values.get("rel") == "canonical":
            self.canonical = values["href"]
        elif tag in {"a", "link", "img", "script", "source"}:
            self.links += [values[name] for name in ("href", "src") if values.get(name)]


class QuietHandler(SimpleHTTPRequestHandler):
    """
    Serves the site with no line for each request.
    """

    def log_message(self, format: str, *args: object) -> None:
        """
        Say nothing.

        Args:
            format (str): The message.
            *args (object): Its values.
        """


def read_pages(dist: Path) -> dict[str, PageParser]:
    """
    Read every page of the site.

    Args:
        dist (Path): The folder of the build.

    Returns:
        dict[str, PageParser]: Each page by its path, such as `why/index.html`.
    """
    pages: dict[str, PageParser] = {}

    for path in sorted(dist.rglob("*.html")):
        parser: PageParser = PageParser()
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path.relative_to(dist).as_posix()] = parser

    return pages


def base_path(pages: dict[str, PageParser]) -> str:
    """
    Find where the site lives, from the address that its home page says it has.

    Args:
        pages (dict[str, PageParser]): The pages.

    Returns:
        str: The path, with a slash at both ends, such as `/rattle-streaming-poc/`.
    """
    return urlsplit(pages["index.html"].canonical).path


def link_error(dist: Path, pages: dict[str, PageParser], name: str, link: str) -> str | None:
    """
    Say what is wrong with a link.

    Args:
        dist (Path): The folder of the build.
        pages (dict[str, PageParser]): Its pages.
        name (str): The page that has the link.
        link (str): The target, as written.

    Returns:
        str | None: The error, or None when the link is right or leaves the site.
    """
    base: str = base_path(pages)
    target: str = urljoin(f"{HOST}{base}{name.removesuffix('index.html')}", link)

    if not target.startswith(f"{HOST}/"):
        return None

    path: str = unquote(urlsplit(target).path)
    anchor: str = unquote(urlsplit(target).fragment)
    file: str = path.removeprefix(base) + ("index.html" if path.endswith("/") else "")

    if not path.startswith(base) or not (dist / file).is_file():
        return f"{name}: broken link: {link}"

    if anchor and file in pages and anchor not in pages[file].anchors:
        return f"{name}: no such heading: {link}"

    return None


def check_links(dist: Path, pages: dict[str, PageParser]) -> list[str]:
    """
    Check the links between the pages.

    Args:
        dist (Path): The folder of the build.
        pages (dict[str, PageParser]): Its pages.

    Returns:
        list[str]: The errors.
    """
    return [
        error
        for name, page in pages.items()
        for link in page.links
        if (error := link_error(dist, pages, name, link))
    ]


@contextmanager
def serve(dist: Path, base: str) -> Iterator[str]:
    """
    Serve the site under the same path as on GitHub Pages, so a script with a wrong address fails.

    Args:
        dist (Path): The folder of the build.
        base (str): The path, with a slash at both ends.

    Yields:
        str: The address of the home page.
    """
    with TemporaryDirectory() as folder:
        (Path(folder) / base.strip("/")).symlink_to(dist)
        handler = partial(QuietHandler, directory=folder)

        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()

            try:
                yield f"http://127.0.0.1:{server.server_port}{base}"
            finally:
                server.shutdown()


def draw(browser: Browser, url: str, count: int, timeout: int) -> list[str]:
    """
    Open a page and wait until its diagrams are drawn.

    Args:
        browser (Browser): The browser.
        url (str): The address of the page.
        count (int): How many diagrams it has.
        timeout (int): How long to wait, in milliseconds.

    Returns:
        list[str]: The errors of the page.
    """
    problems: list[str] = []

    with browser.new_page() as page:
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url)

        try:
            page.wait_for_function(DRAWN, arg=count, timeout=timeout)
        except Error:
            problems.append("a diagram was not drawn")

        if page.locator("svg[aria-roledescription=error]").count():
            problems.append("a diagram has an error")

    return problems


def check_diagrams(
    dist: Path, pages: dict[str, PageParser], timeout: int = DRAW_TIMEOUT
) -> tuple[int, list[str]]:
    """
    Open every page that has a diagram and see whether each one is drawn.

    Args:
        dist (Path): The folder of the build.
        pages (dict[str, PageParser]): Its pages.
        timeout (int): How long to wait for each page, in milliseconds.

    Returns:
        tuple[int, list[str]]: How many diagrams there are, and the errors.
    """
    counts: dict[str, int] = {
        name: count
        for name in pages
        if (count := (dist / name).read_text(encoding="utf-8").count(DIAGRAM))
    }

    with (
        serve(dist, base_path(pages)) as home,
        sync_playwright() as playwright,
        playwright.chromium.launch() as browser,
    ):
        errors: list[str] = [
            f"{name}: {problem}"
            for name, count in counts.items()
            for problem in draw(browser, home + name, count, timeout)
        ]

    return sum(counts.values()), errors


def main(dist: Path = DIST) -> int:
    """
    Check the whole site and print the errors.

    Args:
        dist (Path): The folder of the build.

    Returns:
        int: 0 when there are none, 1 otherwise.
    """
    if not (dist / "index.html").is_file():
        print(f"No site in {dist}: run `npm run build` in site/ first.", file=sys.stderr)

        return 1

    pages: dict[str, PageParser] = read_pages(dist)
    diagrams, broken = check_diagrams(dist, pages)
    errors: list[str] = check_links(dist, pages) + broken

    if not diagrams:
        errors.append("no diagram found: did their markup change?")

    print("\n".join([*errors, f"{len(errors)} error(s), {len(pages)} pages, {diagrams} diagrams."]))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
