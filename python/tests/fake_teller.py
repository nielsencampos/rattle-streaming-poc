"""
Does what `rattle/log/teller` does, in Python: writes log lines and says how many went out. The
tests of `check_log.py` run it in the place of the real one, which needs the compiler of Rattle, and
break it to see that the check notices.
"""

import os
import select
import sys
import time

from check_log import LEVELS, expected_line


def tell(level: str, text: bytes) -> bool:
    """
    Writes one line, only if there is room.

    Args:
        level (str): The name of the level.
        text (bytes): The text.

    Returns:
        bool: True if the whole line went out.
    """
    line = expected_line(time.time_ns() // 1_000_000, level, text).encode()
    ask = select.poll()
    ask.register(2, select.POLLOUT)
    if ask.poll(0) != [(2, select.POLLOUT)]:
        return False
    try:
        return os.write(2, line) == len(line)
    except OSError:
        return False


times = int(sys.argv[2])
went = sum(tell(LEVELS[int(sys.argv[1])], os.environb[b"TELLER_TEXT"]) for _ in range(times))
os.write(1, f"{went} of {times}\n".encode())
