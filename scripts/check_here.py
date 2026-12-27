"""Runs the proved program `rattle/here` against real servers, and checks its exit codes.

The proof says what the program does with an answer. This says that it meets a real network.
"""

import socket
import subprocess
import sys
import threading

GREETING = b"I'm here, World!"
CASES = [
    ("the same bytes", GREETING, 0),
    ("other bytes", b"I'm not here :-(", 5),
    ("half of them", GREETING[:8], 4),
    ("no server", None, 2),
]


def answer_once(listener: socket.socket, reply: bytes, received: list[bytes]) -> None:
    """
    Accepts one client, keeps what it sends and replies.

    Args:
        listener (socket.socket): Where the client comes in.
        reply (bytes): What it gets.
        received (list[bytes]): Gets what it sent.
    """
    client, _ = listener.accept()
    with client:
        received.append(client.recv(64))
        client.sendall(reply)


def run_case(program: str, reply: bytes | None) -> tuple[int, list[bytes]]:
    """
    Runs the program with a server at its port, or with none.

    Args:
        program (str): The path of the program.
        reply (bytes | None): What the server says, or None for no server.

    Returns:
        tuple[int, list[bytes]]: The exit code, and what the server got.

    Raises:
        subprocess.TimeoutExpired: If the program takes more than 10 seconds.
    """
    received: list[bytes] = []
    if reply is None:
        return subprocess.run([program], timeout=10, check=False).returncode, received
    with socket.create_server(("127.0.0.1", 7777)) as listener:
        listener.settimeout(5)
        server = threading.Thread(target=answer_once, args=(listener, reply, received))
        server.start()
        code = subprocess.run([program], timeout=10, check=False).returncode
        server.join()
    return code, received


def main() -> int:
    """
    Runs every case.

    Returns:
        int: 1 if any went wrong, or 0.

    Raises:
        subprocess.TimeoutExpired: As in `run_case`.
    """
    failures = 0
    for name, reply, expected in CASES:
        code, received = run_case(sys.argv[1], reply)
        is_right = code == expected and received == ([] if reply is None else [GREETING])
        failures += not is_right
        print(
            f"{'ok' if is_right else 'WRONG'}: {name}: exit code {code}, the server got {received}"
        )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
