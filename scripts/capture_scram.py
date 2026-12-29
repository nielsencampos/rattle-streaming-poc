"""
Capture Scram

Keep one login with a password in a real PostgreSQL 19, by SCRAM-SHA-256. The client is written
here, with what comes with Python, from RFC 5802 and RFC 7677, and not by the Rattle code: so a test
of Rattle compares two programs that share nothing. The bytes go to
`testdata/postgres-19.0/scram/`.

THE PASSWORD IS AN EXAMPLE, made up for this capture: whoever has these bytes can try passwords
against them. The PostgreSQL is the one of `capture_postgres.py`: a container of its own, which goes
away at the end. In `python/`:

    uv run python ../scripts/capture_scram.py --out /tmp/capture
"""

import argparse
import base64
import hashlib
import hmac
import signal
import struct
import sys
from pathlib import Path
from typing import Final

import psycopg
from psycopg.sql import SQL, Literal

from capture_postgres import OUT as POSTGRES
from capture_postgres import server
from capture_session import Client, Exchange, keep, message

OUT: Final[Path] = POSTGRES / "scram"
PASSWORD: Final[str] = "made-up-example"
NONCE: Final[bytes] = b"YW4gZXhhbXBsZSBub25jZSE/"  # the Base64 of 18 bytes, always the same here


def sign(key: bytes, text: bytes) -> bytes:
    """
    Make the HMAC of a text, with SHA-256.

    Args:
        key (bytes): The key.
        text (bytes): The text.

    Returns:
        bytes: 32 bytes.
    """
    return hmac.digest(key, text, "sha256")


def answer(password: str, bare: bytes, given: bytes) -> tuple[bytes, bytes]:
    """
    Answer the first message of the server.

    Args:
        password (str): The password.
        bare (bytes): The first message of the client, without its first three bytes.
        given (bytes): The first message of the server.

    Returns:
        tuple[bytes, bytes]: The last message of the client, and the one to expect of the server.
    """
    parts = dict(part.split(b"=", 1) for part in given.split(b","))
    salt, count = base64.b64decode(parts[b"s"]), int(parts[b"i"])
    salted = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, count)
    key = sign(salted, b"Client Key")
    without = b"c=biws,r=" + parts[b"r"]
    text = b",".join((bare, given, without))
    signature = sign(hashlib.sha256(key).digest(), text)
    proof = bytes(a ^ b for a, b in zip(key, signature, strict=True))
    expected = b"v=" + base64.b64encode(sign(sign(salted, b"Server Key"), text))
    return without + b",p=" + base64.b64encode(proof), expected


def login(port: int) -> list[Exchange]:
    """
    Enter with the password.

    Args:
        port (int): The port of PostgreSQL on 127.0.0.1.

    Returns:
        list[Exchange]: The three exchanges: the start, the first message and the last one.

    Raises:
        ValueError: The server did not sign.
    """
    with psycopg.connect(f"host=127.0.0.1 port={port} user=postgres", autocommit=True) as admin:
        create = SQL("create role asks login password {}").format(Literal(PASSWORD))
        admin.execute(create)
    client = Client(port)
    words = b"user\0asks\0database\0postgres\0client_encoding\0UTF8\0\0"
    start = message(b"", struct.pack(">i", 3 << 16) + words)
    offered = client.ask(start)
    bare = b"n=,r=" + NONCE
    said = b"n,," + bare
    first = message(b"p", b"SCRAM-SHA-256\0" + struct.pack(">i", len(said)) + said)
    given = client.ask(first)
    proved, expected = answer(PASSWORD, bare, given[9:])
    last = message(b"p", proved)
    entered = client.ask(last)
    client.close()
    if not entered.startswith(message(b"R", struct.pack(">i", 12) + expected)):
        raise ValueError("the server did not sign")
    note = f"The password is an example, made up: {PASSWORD}."
    return [
        Exchange("start", "A server that asks for SCRAM-SHA-256.", start, offered),
        Exchange("first", f"The first message of each side. {note}", first, given),
        Exchange("last", f"The proof, the signature and the entry. {note}", last, entered),
    ]


def main(arguments: list[str] | None = None) -> int:
    """
    Capture the login.

    Args:
        arguments (list[str] | None): The command line, or None for the real one.

    Returns:
        int: 0.

    Raises:
        ValueError: As in `keep`, `login` and `server`.
        RuntimeError: As in `server`.
        TimeoutError: As in `server`.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--out", type=Path, default=OUT, help="the folder of the JSON files")
    out: Path = parser.parse_args(arguments).out
    with server() as port:
        keep(login(port), out)
    return 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
