"""
Writes the log lines of docs/adr/0045-one-line-that-may-be-lost.md on the standard error.
"""

import os
import select
import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Final, Literal

type Level = Literal["INFO", "WARNING", "ERROR"]

STANDARD_ERROR: Final[int] = 2
MAX_TEXT: Final[int] = 512  # bytes of the text, before anything is replaced
LAST_MS: Final[int] = 253_402_300_799_999
EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=UTC)
BACKSLASH: Final[int] = 92


def line_of(time_ms: int, level: Level, text: bytes) -> bytes:
    """
    Write a line, which has only printable ASCII and one line break at its end.

    Args:
        time_ms (int): Milliseconds since 1970, in UTC.
        level (Level): How serious it is.
        text (bytes): What happened. Only its first 512 bytes go in.

    Returns:
        bytes: The line.
    """
    moment: datetime = EPOCH + timedelta(milliseconds=min(max(time_ms, 0), LAST_MS))
    when: str = moment.isoformat(timespec="milliseconds").removesuffix("+00:00")
    shown: str = "".join(
        chr(byte) if 32 <= byte <= 126 and byte != BACKSLASH else f"\\x{byte:02x}"
        for byte in text[:MAX_TEXT]
    )
    dots: str = "..." if len(text) > MAX_TEXT else ""

    return f"{when}Z {level} {shown}{dots}\n".encode("ascii")


class Log:
    """
    The log of the program. A line that finds no room is lost, and counted: nothing waits for it.
    """

    def __init__(self) -> None:
        """
        Start with no line lost. If the standard error is closed, nothing else takes its number.
        """
        self.lost: int = 0

        try:
            os.fstat(STANDARD_ERROR)
        except OSError:
            nowhere: int = os.open(os.devnull, os.O_WRONLY)

            if nowhere != STANDARD_ERROR:
                os.dup2(nowhere, STANDARD_ERROR)
                os.close(nowhere)

    def write(self, level: Level, text: str) -> None:
        """
        Write a line, or count it as lost.

        The count goes first, in a line of its own, and only starts over if that line goes out. If
        it does not, this one is not tried, so that no line goes out before the count.

        Args:
            level (Level): How serious it is.
            text (str): What happened, with no password and nothing of a message.
        """
        if self.lost and self.send("WARNING", f"{self.lost} log lines lost"):
            self.lost = 0

        if self.lost or not self.send(level, text):
            self.lost += 1

    def send(self, level: Level, text: str) -> bool:
        """
        Give a line to Linux at once, if there is room for it.

        Args:
            level (Level): How serious it is.
            text (str): What happened.

        Returns:
            bool: True if Linux took all of it.
        """
        line: bytes = line_of(time.time_ns() // 1_000_000, level, text.encode(errors="replace"))

        try:
            room = select.poll()
            room.register(STANDARD_ERROR, select.POLLOUT)

            if not any(event & select.POLLOUT for _, event in room.poll(0)):
                return False

            return os.write(STANDARD_ERROR, line) == len(line)
        except OSError:
            return False

    def catch_the_rest(self) -> None:
        """
        Make an error that nobody expected a line too, in place of a traceback.

        A traceback has the text of the error and of what caused it, and PostgreSQL puts the whole
        row there. So only the kind of the error and its place go out.
        """
        sys.excepthook = self.broke
        threading.excepthook = lambda it: self.broke(it.exc_type, it.exc_value, it.exc_traceback)
        sys.unraisablehook = lambda it: self.broke(it.exc_type, it.exc_value, it.exc_traceback)

    def broke(
        self, kind: type[BaseException], _: BaseException | None, trace: TracebackType | None
    ) -> None:
        """
        Write where an error that nobody expected came from.

        Args:
            kind (type[BaseException]): Its class.
            _ (BaseException | None): The error, which is not written.
            trace (TracebackType | None): The calls that led to it.
        """
        where: str = "an unknown place"

        while trace is not None:
            where = f"{Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}"
            trace = trace.tb_next

        self.write("ERROR", f"broke: {kind.__name__} at {where}")


# What a part of the program receives to tell what happened.
type Tell = Callable[[Level, str], None]
