"""
SIGTERM and SIGINT: they end a wait at once, and never a save.
"""

import signal
import time
from collections.abc import Iterator
from contextlib import contextmanager


class Leave(BaseException):
    """
    Somebody asked the program to leave. It is no error, so no `except Exception` keeps it.
    """


class Signals:
    """
    Remembers that a signal came, and interrupts only what may be interrupted.
    """

    def __init__(self) -> None:
        """
        Take both signals from here on.
        """
        self.came: bool = False
        self.may_interrupt: bool = False

        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, self.hear)

    def hear(self, *_: object) -> None:
        """
        Take a signal.

        Raises:
            Leave: If the program is in something that may be interrupted.
        """
        self.came = True

        if self.may_interrupt:
            raise Leave

    def check(self) -> None:
        """
        Leave if a signal came.

        Raises:
            Leave: If one did.
        """
        if self.came:
            raise Leave

    @contextmanager
    def interrupting(self) -> Iterator[None]:
        """
        Let a signal end what is inside, also one that came before.

        Yields:
            None: While it may.

        Raises:
            Leave: When a signal comes.
        """
        self.may_interrupt = True

        try:
            self.check()
            yield
        finally:
            self.may_interrupt = False

    def sleep(self, seconds: float) -> None:
        """
        Wait, or leave as soon as a signal comes.

        Args:
            seconds (float): How long.

        Raises:
            Leave: When a signal comes.
        """
        with self.interrupting():
            time.sleep(seconds)
