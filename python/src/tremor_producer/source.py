"""
Where the feeds are, how often to ask for each one, and how long to wait after an error.
"""

import re
import urllib.request
from dataclasses import dataclass
from http import HTTPStatus
from typing import Final
from urllib.error import HTTPError

USGS: Final[str] = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary"
TIMEOUT_SECONDS: Final[float] = 30
FIRST_RETRY_SECONDS: Final[float] = 60
LAST_RETRY_SECONDS: Final[float] = 900


@dataclass
class Source:
    """
    One feed, and what is known about the last time that it was read.
    """

    name: str
    url: str
    interval: float  # seconds
    last_modified: str | None = None  # of the last text whose events are all in Kafka
    max_age: float = 0  # seconds that the last answer is good for
    failures: int = 0  # in a row
    due: float = 0  # when to read it again

    def fetch(self) -> tuple[bytes, str | None] | None:
        """
        Ask for the feed, unless it is still the one whose events are all in Kafka.

        Returns:
            tuple[bytes, str | None] | None: The text and its Last-Modified, or None if the feed has
                not changed.

        Raises:
            OSError: If there is no answer in time, or if it is an error.
            http.client.HTTPException: If the answer is cut short.
        """
        headers = {"If-Modified-Since": self.last_modified} if self.last_modified else {}
        request = urllib.request.Request(self.url, headers=headers)

        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                self.remember_max_age(response.headers["Cache-Control"])

                return response.read(), response.headers["Last-Modified"]
        except HTTPError as error:
            with error:
                if error.code != HTTPStatus.NOT_MODIFIED:
                    raise

                self.remember_max_age(error.headers["Cache-Control"])

                return None

    def remember_max_age(self, cache_control: str | None) -> None:
        """
        Keep the time for which the server asks not to be asked again.

        Args:
            cache_control (str | None): The header, such as `public, max-age=60`.
        """
        found = re.search(r"\bmax-age=(\d+)", cache_control or "")
        self.max_age = float(found.group(1)) if found else 0

    def schedule(self, now: float, *, failed: bool) -> None:
        """
        Choose when to read the feed again. After an error the wait starts at a minute and doubles.

        Args:
            now (float): The time, in seconds.
            failed (bool): Whether this reading failed.
        """
        self.failures = self.failures + 1 if failed else 0
        wait: float = max(self.interval, self.max_age)

        if failed:
            # The exponent has a limit too, so that a week of errors does not make a huge number.
            doubled: float = FIRST_RETRY_SECONDS * 2 ** min(self.failures - 1, 10)
            wait = min(doubled, LAST_RETRY_SECONDS)

        self.due = now + wait


def usgs_sources() -> list[Source]:
    """
    List the feeds of the project. The week goes first: it is the one with older versions.

    Returns:
        list[Source]: The feeds, none of them read yet.
    """
    return [
        Source("all_week", f"{USGS}/all_week.geojson", interval=3600),
        Source("all_day", f"{USGS}/all_day.geojson", interval=60),
    ]
