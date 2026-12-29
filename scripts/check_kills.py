"""Kills the proved PostgreSQL client, and a real PostgreSQL 19, in the middle of batches.

The program reads the offset and saves batches from it, and this starts it again each time that it
ends. The table has no key on purpose: with one, PostgreSQL would refuse a batch that comes twice,
and hide it. So only the offset keeps each event there once, with `UPDATE … WHERE next = <the value
read>`. After each end, the table must have exactly the events before the offset, and what the
program said of its last batch must be true. Each start enters with a password, which takes a part
of its life, so the log of PostgreSQL says how many of the programs died with rows written and no
COMMIT. The containers go away at the end. Needs Docker and strace, and takes about half a minute.
"""

import os
import random
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from capture_postgres import container, port_of, wait_for
from capture_session import COMMIT
from check_postgres import (
    LOCKED,
    NOBODY,
    PASSWORD,
    WAIT_S,
    Admin,
    environment,
    let_go,
    logs,
    one,
    program,
    stall,
    waits,
)
from check_sql import Case, verdict
from real_kafka import docker

type Found = Iterator[Case]
CALLS = "socket,connect,poll,sendto,recvfrom,close,write"
ROUNDS_S = 20.0
# How long a program lives at most, before it is killed at random.
LIVES_S = (0.005, 0.02, 0.1)
DEATHS = 10  # how many of them, at least, have to die in the middle of a batch
OUTAGES = ("restart", "kill", "process") * 4
# How long the clients work before each outage, in seconds.
CALM_S = (0.1, 0.6)
END, EACH = 1500, 5
FAR = 1_000_000_000
NO_WHERE = "update progress set next = $1 where topic = $2 and $3 is not null"


@dataclass
class Place:
    """A PostgreSQL, the program, and the ends that the program had."""

    path: str
    name: str
    ends: Counter[str] = field(default_factory=Counter)

    def connect(self) -> Admin:
        """
        Connects to PostgreSQL, and waits while it comes back.

        Returns:
            Admin: The connection, where each command is saved by itself.

        Raises:
            psycopg.OperationalError: If PostgreSQL does not answer in `WAIT_S`.
            RuntimeError: If the container still has no port then.
            IndexError: If Docker still shows no port then.
        """
        deadline = time.monotonic() + WAIT_S
        while True:
            try:
                port = port_of(self.name)
                return psycopg.connect(
                    f"host=127.0.0.1 port={port} user=postgres dbname=postgres password={PASSWORD}",
                    autocommit=True,
                    connect_timeout=2,
                )
            except psycopg.OperationalError, RuntimeError, IndexError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.05)

    def command(self, end: int, count: int, port: int = 0) -> list[str]:
        """
        Writes the command that saves batches of `count` events up to `end`.

        Args:
            end (int): The offset where the program ends.
            count (int): How many events each batch has.
            port (int): Where it connects, or 0 for the PostgreSQL itself.

        Returns:
            list[str]: The words of the command.

        Raises:
            RuntimeError: As in `port_of`.
        """
        numbers = (port or port_of(self.name), 5000, 5000, end, count, 0)
        return [self.path, *map(str, numbers)]


def empty(admin: Admin) -> None:
    """
    Leaves the tables as new: no event, and the offset at 0.

    Args:
        admin (Admin): The connection to PostgreSQL.
    """
    admin.execute("drop table if exists event, progress")
    admin.execute("create table event(id text, n bigint)")
    admin.execute("create table progress(topic text primary key, next bigint)")
    admin.execute("insert into progress values ('quakes', 0)")


def kept(admin: Admin) -> tuple[int, str]:
    """
    Checks that each event before the offset is there once, and no other.

    Args:
        admin (Admin): The connection to PostgreSQL.

    Returns:
        tuple[int, str]: The offset, and what is wrong with the events, or nothing.
    """
    row = admin.execute(
        "select (select next from progress), count(*), count(distinct n), coalesce(max(n) + 1, 0)"
        " from event"
    ).fetchone()
    assert row is not None
    return row[0], "" if len(set(row)) == 1 else f"next, events, different ones, last: {row}"


def batches(said: str) -> list[int]:
    """
    Finds the batches that a program said to be saved.

    Args:
        said (str): What the program said.

    Returns:
        list[int]: The offset after each one.
    """
    return [int(number) for number in re.findall(r"^saved (\d+)$", said, re.MULTILINE)]


def is_true(said: str, start: int, count: int, offset: int) -> str:
    """
    Compares what a program said with the offset, when nobody else was there.

    Args:
        said (str): What the program said.
        start (int): The offset when it began.
        count (int): How many events each batch has.
        offset (int): The offset now.

    Returns:
        str: What is not true, or nothing.
    """
    told = batches(said)
    last = told[-1] if told else start
    if told != list(range(start + count, last + 1, count)):
        return f"it skipped a batch: {said}"
    # A program that was killed, or that does not know, may have saved one batch more.
    more = (last, last + count) if "not known" in said or "; same" not in said else (last,)
    return "" if offset in more else f"the offset is {offset}, and it said: {said}"


def ending(said: str) -> str:
    """
    Finds the last thing that a program said.

    Args:
        said (str): What the program said.

    Returns:
        str: Its last line, without the numbers of the batch, or `finished` if nothing is left.
    """
    last = said.rsplit("\n", 1)[-1].split("; same", 1)[0]
    return re.sub(r"^(from|offset) \d+(: )?", "", last) or "finished"


def after(place: Place, said: str, start: int, count: int) -> tuple[int, str]:
    """
    Waits until PostgreSQL ended all that a program left there, and checks what stayed. It asks
    again if PostgreSQL goes away in the middle.

    Args:
        place (Place): The PostgreSQL and the program.
        said (str): What the program said.
        start (int): The offset when it began.
        count (int): How many events each batch has.

    Returns:
        tuple[int, str]: The offset now, and what is wrong, or nothing.

    Raises:
        psycopg.OperationalError: If PostgreSQL still goes away after `WAIT_S`, or as in
            `Place.connect`.
        IndexError: As in `Place.connect`.
        RuntimeError: As in `Place.connect`.
    """
    deadline = time.monotonic() + WAIT_S
    while True:
        try:
            with place.connect() as admin:
                if not waits(admin, NOBODY):
                    return start, "PostgreSQL still has its connection"
                offset, problem = kept(admin)
            return offset, problem or is_true(said, start, count, offset)
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise


def run(command: list[str]) -> str:
    """
    Runs a program to its end.

    Args:
        command (list[str]): The words of the command.

    Returns:
        str: What it said.
    """
    return subprocess.run(
        command, capture_output=True, text=True, timeout=60, env=environment()
    ).stderr


def tell_more(admin: Admin) -> None:
    """
    Asks PostgreSQL to write who enters, and before each line the number of the transaction. It is 0
    until the transaction writes a row.

    Args:
        admin (Admin): The connection to PostgreSQL.
    """
    admin.execute("alter system set log_connections = 'on'")
    admin.execute("alter system set log_line_prefix = '%x '")
    admin.execute("select pg_reload_conf()")


def deaths(name: str) -> tuple[int, int]:
    """
    Counts in the log of PostgreSQL the programs that entered, and the ones that left with rows
    written and no COMMIT. One that died after it sent COMMIT is not in the second number.

    Args:
        name (str): The name of the container.

    Returns:
        tuple[int, int]: The two numbers.
    """
    told = logs(name)
    lost = r"^[1-9]\d* LOG:  unexpected EOF on client connection with an open transaction$"
    entered = re.findall(r"connection authorized: .*application_name=saver", told)
    return len(entered), len(re.findall(lost, told, re.MULTILINE))


# ---- Killed before each system call


def killed_at_calls(place: Place) -> Found:
    """
    Kills the program before each system call of a batch. `strace` counts each name apart.

    Args:
        place (Place): The PostgreSQL and the program.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.command` and `after`.
        IndexError: As in `after`.
        psycopg.OperationalError: As in `after`.
    """
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "calls"
        watch = ["strace", "-qq", "-o", str(out), "-e", f"trace={CALLS}", "-e", "signal=none"]
        run([*watch, *place.command(3, 3)])
        names = Counter(line.split("(", 1)[0] for line in out.read_text().splitlines())
    start, problems, saved = 3, list[str](), Counter[bool]()
    calls = [(name, number) for name in names for number in range(1, names[name] + 1)]
    for name, number in calls:
        inject = [f"--inject={name}:signal=SIGKILL:when={number}", "-e", f"trace={name}"]
        quiet = ["strace", "-qq", "-o", "/dev/null", *inject, "-e", "signal=none"]
        said = run([*quiet, *place.command(start + 3, 3)])
        offset, wrong = after(place, said, start, 3)
        saved[offset > start] += "; same" not in said
        if not wrong:
            again = run(place.command(start + 3, 3))
            start, wrong = after(place, again, offset, 3)
        if wrong:
            problems.append(f"{name} {number}: {wrong}")
            break
    yield "killed before each system call: what went wrong", problems, []
    about = f"killed before {saved.total()} calls, and the batch was saved in {saved[True]} of them"
    yield about, saved[True] > 0 and saved[False] > 0, True
    entered, writing = deaths(place.name)
    yield f"    {writing} of them with rows written and no COMMIT", writing > 0, True


# ---- The connection cut at COMMIT


def carry(client: socket.socket, server: socket.socket, how: str) -> None:
    """
    Carries the bytes between both, and leaves at COMMIT.

    Args:
        client (socket.socket): The connection of the program.
        server (socket.socket): The connection to PostgreSQL.
        how (str): What happens to COMMIT, in the words of `cut_at_commit`. If it arrives,
            PostgreSQL answers it first.
    """
    while True:
        for ready in select.select([client, server], [], [])[0]:
            data = ready.recv(65_536)
            if not data:
                return
            if data != COMMIT:
                (server if ready is client else client).sendall(data)
                continue
            if how == "half of it arrived":
                server.sendall(data[: len(data) // 2])
            if how == "it arrived":
                server.sendall(data)
                while not data.endswith(b"Z\0\0\0\5I"):
                    data += server.recv(65_536)
            return


@contextmanager
def cutting(port: int, how: str) -> Iterator[int]:
    """
    Opens a proxy that cuts the first connection at its COMMIT.

    Args:
        port (int): Where PostgreSQL is.
        how (str): What happens to COMMIT, in the words of `cut_at_commit`.

    Yields:
        int: The port of the proxy.
    """
    with socket.create_server(("127.0.0.1", 0)) as listener:

        def serve() -> None:
            """Takes one client."""
            try:
                client, _ = listener.accept()
            except OSError:
                return
            with client, socket.create_connection(("127.0.0.1", port)) as server:
                carry(client, server, how)

        thread = threading.Thread(target=serve)
        thread.start()
        try:
            yield listener.getsockname()[1]
        finally:
            # The program has ended. If it never connected, this ends the wait for it.
            listener.shutdown(socket.SHUT_RDWR)
            thread.join()


def cut_at_commit(place: Place, admin: Admin) -> Found:
    """
    Cuts the connection before COMMIT arrives, in the middle of it, and after it. The program can't
    tell them apart, and the next one goes on from what is there.

    Args:
        place (Place): The PostgreSQL and the program.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.command`, `after` and `port_of`.
        IndexError: As in `after`.
        psycopg.OperationalError: As in `after`.
    """
    empty(admin)
    start = 0
    for how, more in (("it did not arrive", 0), ("half of it arrived", 0), ("it arrived", 3)):
        with cutting(port_of(place.name), how) as port:
            said = run(place.command(start + 3, 3, port))
        offset, wrong = after(place, said, start, 3)
        yield f"COMMIT, {how}", ending(said).split(":")[0], "not known"
        yield "    what stayed", (offset, wrong), (start + more, "")
        start, wrong = after(place, run(place.command(start + 3, 3)), offset, 3)
        yield "    after the next program", wrong, ""


# ---- Two at once


def second_try(place: Place, admin: Admin) -> Found:
    """
    After "not known", tries the same batch again while the first COMMIT still waits.

    Args:
        place (Place): The PostgreSQL and the program.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `port_of`.
        TimeoutError: As in `stall`.
    """
    once = program(place.path, port_of(place.name))
    for moves, about in (("", "with the WHERE"), (NO_WHERE, "without the WHERE")):
        empty(admin)
        first, _ = stall(admin, once, 0)
        with ThreadPoolExecutor(1) as pool:
            again = pool.submit(once, first, 1, "", "", moves)
            yield f"{about}, the second try waits", waits(admin, LOCKED), True
            let_go(admin)
            said = again.result()
        _, wrong = kept(admin)
        if moves:
            yield f"{about}, it ends", said, f"offset {first}; saved; offset {first + 1}"
            yield "    and one event is there twice", wrong != "", True
        else:
            refused = f"offset {first}; not saved: command 1 changed 0 rows"
            yield f"{about}, it ends", said, refused
            yield "    what is wrong in the table", wrong, ""


def to_the_end(place: Place) -> tuple[list[int], Counter[str]]:
    """
    Runs the program for each batch until that batch is saved, by it or by the other one.

    Args:
        place (Place): The PostgreSQL and the program.

    Returns:
        tuple[list[int], Counter[str]]: The offset after each batch that it said to be saved, and
            how many times it ended in each way.

    Raises:
        RuntimeError: As in `Place.command` and `port_of`.
        AssertionError: If it ends in a way that is not expected, or if all of it takes more than a
            minute.
    """
    told, ends = list[int](), Counter[str]()
    port = port_of(place.name)
    deadline = time.monotonic() + 60
    for end in range(EACH, END + 1, EACH):
        last = ""
        while last != "finished":
            said = run(place.command(end, EACH, port))
            told += batches(said)
            last = re.sub(r"^not saved: command .*", "refused", ending(said))
            ends[last] += 1
            if last not in ("finished", "refused") or time.monotonic() > deadline:
                raise AssertionError(said)
    return told, ends


def together(place: Place, admin: Admin) -> Found:
    """
    Two programs save the same batches at once. Each batch has to be of only one of them.

    Args:
        place (Place): The PostgreSQL and the program.
        admin (Admin): The connection to PostgreSQL.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        AssertionError: As in `to_the_end`.
        RuntimeError: As in `to_the_end`.
    """
    empty(admin)
    with ThreadPoolExecutor(2) as pool:
        (one_told, one_ends), (other_told, other_ends) = pool.map(to_the_end, [place] * 2)
    yield "two programs at once: what stayed", kept(admin), (END, "")
    every = list(range(EACH, END + 1, EACH))
    yield "    each batch said once", sorted(one_told + other_told) == every, True
    refused = (one_ends + other_ends)["refused"]
    yield (
        f"    {len(one_told)} and {len(other_told)} batches, {refused} refused",
        (min(len(one_told), len(other_told), refused) > 0),
        True,
    )


# ---- At random


def killed_at_random(place: Place, admin: Admin, seed: int) -> Found:
    """
    Kills the program at random, or tells it to leave, and starts another at once: what the last one
    left in PostgreSQL may still be ending.

    Args:
        place (Place): The PostgreSQL and the program.
        admin (Admin): The connection to PostgreSQL.
        seed (int): Where the random numbers start.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        RuntimeError: As in `Place.command`.
    """
    empty(admin)
    chance = random.Random(seed)
    until = time.monotonic() + ROUNDS_S
    sent, problems, offsets = Counter[str](), list[str](), {0}
    while time.monotonic() < until and not problems:
        process = subprocess.Popen(
            place.command(FAR, chance.choice((1, 7, 40))),
            stderr=subprocess.PIPE,
            text=True,
            env=environment(),
        )
        time.sleep(chance.choice(LIVES_S) * chance.random())
        how = chance.choice((signal.SIGKILL, signal.SIGKILL, signal.SIGTERM))
        process.send_signal(how)
        said = process.communicate(timeout=20)[1]
        sent[how.name] += 1
        # SIGTERM may come before the program can hear it, and then it is a kill.
        if how == signal.SIGTERM and process.returncode != -how and "; same" not in said:
            problems.append(f"it did not leave well: {process.returncode} {said}")
        told = batches(said)
        offset, wrong = kept(admin)
        problems += [wrong] if wrong else []
        if offset < max([*offsets, *told]):
            problems.append(f"the offset is {offset}, after {max(offsets)}, and it said: {said}")
        offsets.add(offset)
    yield "killed at random: what went wrong", problems, []
    about = f"    {sent['SIGKILL']} kills and {sent['SIGTERM']} SIGTERM, at {len(offsets)} offsets"
    yield f"{about}, over {max(offsets)} events", len(offsets) > 3, True
    yield "    the connection of the last one", waits(admin, NOBODY), True
    entered, writing = deaths(place.name)
    about = f"    {entered} entered, and {writing} died with rows written and no COMMIT"
    yield about, writing >= DEATHS, True


def outage(place: Place, how: str) -> None:
    """
    Stops PostgreSQL and starts it again, kills all of it, or kills only the process that serves the
    program, and then PostgreSQL ends all the others and recovers.

    Args:
        place (Place): The PostgreSQL and the program.
        how (str): Which of them: `restart`, `kill` or `process`.

    Raises:
        IndexError: As in `Place.connect`.
        RuntimeError: As in `Place.connect` and `docker`.
        psycopg.OperationalError: As in `Place.connect`.
        TimeoutError: As in `wait_for`.
    """
    if how == "process":
        with place.connect() as admin:
            pid = one(admin, "select pid from pg_stat_activity where application_name = 'saver'")
        if pid is not None:
            # It may have ended since then, with its program.
            subprocess.run(["docker", "exec", place.name, "kill", "-9", str(pid)], check=False)
        return
    docker("stop" if how == "restart" else "kill", place.name)
    docker("start", place.name)
    wait_for(place.name)


def work(place: Place, stop: threading.Event) -> list[str]:
    """
    Starts the program again each time that it ends, and checks each end.

    Args:
        place (Place): The PostgreSQL and the program. It counts the ends.
        stop (threading.Event): What tells it to end.

    Returns:
        list[str]: What is wrong. The first problem ends it.

    Raises:
        IndexError: As in `after`.
        RuntimeError: As in `after`.
        psycopg.OperationalError: As in `after`.
    """
    start = 0
    while not stop.is_set():
        try:
            command = place.command(FAR, 7)
        except RuntimeError, IndexError:
            time.sleep(0.05)
            continue
        process = subprocess.Popen(command, stderr=subprocess.PIPE, text=True, env=environment())
        while process.poll() is None and not stop.wait(0.01):
            pass
        process.terminate()
        said = process.communicate(timeout=20)[1]
        place.ends[ending(said)] += 1
        start, wrong = after(place, said, start, 7)
        if wrong:
            return [wrong]
    return [] if start > 0 else ["it saved nothing"]


def outages(place: Place, seed: int) -> Found:
    """
    Takes PostgreSQL away again and again while the program works.

    Args:
        place (Place): The PostgreSQL and the program.
        seed (int): Where the random numbers start.

    Yields:
        Found: What each case is about, what it found and what it wanted.

    Raises:
        IndexError: As in `Place.connect`, `outage` and `work`.
        RuntimeError: As in `Place.connect`, `outage` and `work`.
        psycopg.OperationalError: As in `Place.connect`, `outage` and `work`.
        TimeoutError: As in `outage`.
    """
    chance = random.Random(seed)
    with place.connect() as admin:
        empty(admin)
    stop = threading.Event()
    with ThreadPoolExecutor(1) as pool:
        working: Future[list[str]] = pool.submit(work, place, stop)
        try:
            for how in OUTAGES:
                time.sleep(chance.uniform(*CALM_S))
                outage(place, how)
            time.sleep(CALM_S[1])
        finally:
            stop.set()
        problems = working.result()
    yield f"PostgreSQL away {len(OUTAGES)} times: what went wrong", problems, []
    with place.connect() as admin:
        offset, wrong = kept(admin)
    ends = ", ".join(f"{name} {number}" for name, number in place.ends.most_common())
    yield f"    {offset} events, and the program ended with: {ends}", wrong, ""


# ---- All of them


def in_order(path: str, seed: int) -> list[tuple[str, object, object]]:
    """
    Runs the groups where each step is chosen.

    Args:
        path (str): The path of the program.
        seed (int): Not used.

    Returns:
        list[tuple[str, object, object]]: What each case is about, what it found and what it wanted.

    Raises:
        ValueError: As in `container`.
        RuntimeError: As in `Place.connect`, `container` and `killed_at_calls`.
        TimeoutError: As in `container`.
        IndexError: As in `Place.connect` and `killed_at_calls`.
        psycopg.OperationalError: As in `Place.connect` and `killed_at_calls`.
    """
    with container(PASSWORD) as name:
        place = Place(path, name)
        with place.connect() as admin:
            empty(admin)
            tell_more(admin)
            found = list(killed_at_calls(place))
            for group in (cut_at_commit, second_try, together):
                found += group(place, admin)
    return found


def by_chance(path: str, seed: int) -> list[tuple[str, object, object]]:
    """
    Runs the kills at random.

    Args:
        path (str): The path of the program.
        seed (int): Where the random numbers start.

    Returns:
        list[tuple[str, object, object]]: What each case is about, what it found and what it wanted.

    Raises:
        ValueError: As in `container`.
        RuntimeError: As in `Place.connect`, `container` and `killed_at_random`.
        TimeoutError: As in `container`.
        IndexError: As in `Place.connect`.
        psycopg.OperationalError: As in `Place.connect`.
    """
    with container(PASSWORD) as name:
        place = Place(path, name)
        with place.connect() as admin:
            tell_more(admin)
            return list(killed_at_random(place, admin, seed))


def without_server(path: str, seed: int) -> list[tuple[str, object, object]]:
    """
    Runs the outages.

    Args:
        path (str): The path of the program.
        seed (int): Where the random numbers start.

    Returns:
        list[tuple[str, object, object]]: What each case is about, what it found and what it wanted.

    Raises:
        ValueError: As in `container`.
        RuntimeError: As in `container` and `outages`.
        TimeoutError: As in `container` and `outages`.
        IndexError: As in `outages`.
        psycopg.OperationalError: As in `outages`.
    """
    with container(PASSWORD) as name:
        return list(outages(Place(path, name), seed))


def main() -> int:
    """
    Runs every group, each with a PostgreSQL of its own, and shows each case.

    Returns:
        int: The exit code: 0, or 1 if any went wrong.
    """
    path = os.path.abspath(sys.argv[1])
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else time.time_ns() % 1_000_000
    print(f"seed {seed}", flush=True)
    with ThreadPoolExecutor(3) as pool:
        groups = [pool.submit(group, path, seed) for group in (in_order, by_chance, without_server)]
        return verdict([case for group in groups for case in group.result()])


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
