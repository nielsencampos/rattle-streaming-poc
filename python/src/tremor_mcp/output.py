"""
Writes the answers on the standard output, and never waits forever for somebody to read them after
the end of the input (docs/mcp.md).
"""

import os
import select
from collections.abc import Callable
from typing import Final, NoReturn

# Linux always has room for this much when it says that a pipe has room.
PIECE_BYTES: Final[int] = 4096
WAIT_MS: Final[int] = 1000
LAST_WAITS: Final[int] = 5


class Output:
    """
    What the library writes the answers on. It only uses `write` and `flush`.
    """

    def __init__(
        self, target: int, is_over: Callable[[], bool], leave: Callable[[], NoReturn]
    ) -> None:
        """
        Prepare it.

        Args:
            target (int): The descriptor where the answers go.
            is_over (Callable[[], bool]): Says whether the input ended.
            leave (Callable[[], NoReturn]): Ends the program.
        """
        self.target: Final[int] = target
        self.is_over: Final[Callable[[], bool]] = is_over
        self.leave: Final[Callable[[], NoReturn]] = leave
        self.room: Final[select.poll] = select.poll()
        self.room.register(target, select.POLLOUT)

    def write(self, text: str) -> None:
        """
        Write an answer, in pieces, each one when there is room for it. It leaves the program if
        the reader is gone, or if there is no room for 5 seconds in a row after the end of the
        input. While the input is open it waits: the assistant is there, and is only slow.

        Args:
            text (str): The answer, with its line break.
        """
        left: bytes = text.encode()
        waits: int = 0

        while left:
            if self.room.poll(WAIT_MS):
                try:
                    left = left[os.write(self.target, left[:PIECE_BYTES]) :]
                except OSError:
                    self.leave()

                waits = 0
            elif self.is_over():
                waits += 1

                if waits == LAST_WAITS:
                    self.leave()

    def flush(self) -> None:
        """
        Do nothing: `write` keeps nothing back.
        """
