"""
Test Check Kafka

The check of the client against a real Kafka must accept a right client and refuse a wrong one. The
brokers here are real too. Only the client is a small one in Python, since the CI does not have the
compiler of Rattle.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
from threading import Thread

import pytest
from confluent_kafka import KafkaException, Producer
from confluent_kafka.admin import AdminClient

import check_kafka
import real_kafka
from fake_broker import FakeBroker

PROGRAM = f"#!{sys.executable}\n" + (Path(__file__).parent / "fake_reader.py").read_text()


@pytest.fixture(autouse=True)
def patience(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Makes the cases shorter, and gives a slow computer more time.

    Args:
        monkeypatch (pytest.MonkeyPatch): Changes the numbers of the check.
    """
    monkeypatch.setattr(check_kafka, "KILLS_S", 15.0)
    monkeypatch.setattr(check_kafka, "WORKERS", 2)
    monkeypatch.setattr(check_kafka, "ENOUGH_KILLS", 5)
    monkeypatch.setattr(check_kafka, "HELD_S", 25.0)
    monkeypatch.setattr(check_kafka, "LATE_TOPIC_S", 5.0)
    monkeypatch.setattr(check_kafka, "PARKED", 4)
    # Python takes its time to leave.
    monkeypatch.setattr(check_kafka, "LEAVES_IN_S", 2.0)
    monkeypatch.setattr(check_kafka, "ENDS_IN_S", 8.0)


def write(path: Path, content: str) -> str:
    """
    Writes a program.

    Args:
        path (Path): The file.
        content (str): What goes in it.

    Returns:
        str: Where it is.
    """
    path.write_text(content)
    path.chmod(0o755)
    return str(path)


def test_the_right_client_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    No case may refuse a client that does what the decisions say, and no broker stays behind.

    Args:
        tmp_path (Path): Where the client goes.
        monkeypatch (pytest.MonkeyPatch): Gives the arguments.
        capsys (pytest.CaptureFixture[str]): Reads what the check says.
    """
    program = write(tmp_path / "reader", PROGRAM)
    monkeypatch.setattr(sys, "argv", ["check_kafka.py", program])

    code = check_kafka.main()

    said = capsys.readouterr().out
    assert (code, "WRONG" in said) == (0, False), said
    # Only its own: another check may be running at the same time.
    left = real_kafka.docker("ps", "-aq", "--filter", f"name=tremor-check-kafka-{os.getpid()}-")
    assert left == ""


WHOLE, KILLS, VERSION = "1 end to end", "3 kill -9 at random", "5 an unknown version"
RANGE, OPEN, HOLES = "7 out of range", "9 transactions", "9 a compacted topic"
SIGTERM, COMPRESSED = "10 SIGTERM with the Fetch at the broker", "11 compression"
FOUND = "        found, after = records(body[name + 26 :], start)\n"
# Each mistake: the case that must see it, the part of the client that is changed, and what takes
# its place.
MISTAKES = {
    "a lost record": (WHOLE, FOUND, FOUND + "        found = found[:-1]\n"),
    "a repeated record": (WHOLE, FOUND, FOUND + "        found = found[:1] + found\n"),
    "the wrong time": (WHOLE, "highest if flags & 8 else when", "when"),
    "null taken as empty": (WHOLE, "None if size < 0 else self.take(size)", "self.take(size)"),
    "the offset before the data": (
        KILLS,
        '        with open(path + ".new", "w")',
        '        open(path, "w").write(f"{upto}\\n")\n        time.sleep(0.05)\n'
        '        with open(path + ".new", "w")',
    ),
    "a function that does not stop": (VERSION, 'letter == "x" or', 'letter == "x" and'),
    "the wrong start of the log": (RANGE, "offset(server, sent + 1, -2)", "0"),
    "control batches given": (OPEN, "if not flags & 32:", "if True:"),
    "a hole that moves the offset back": (HOLES, "after = base + last + 1", "after = base + 1"),
    "a client that ignores SIGTERM": (
        SIGTERM,
        "signal.set_wakeup_fd(awake)\n",
        "",
    ),
    "a compressed batch passed over": (
        COMPRESSED,
        '            raise Fault(f"request 1 compressed by {flags & 7}")',
        "            after = base + last + 1\n            continue",
    ),
}


def test_a_producer_that_went_mute_does_not_fail_the_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    If the producer of the test never writes again, a new one writes, and the case says so.

    Args:
        tmp_path (Path): The folder of the case.
        monkeypatch (pytest.MonkeyPatch): Makes the wait shorter.
    """
    monkeypatch.setattr(check_kafka, "FLUSH_S", 1)
    mute = Producer({"bootstrap.servers": "127.0.0.1:1", "log_level": 0})
    mute.produce("topic", b"lost")
    with FakeBroker("topic") as server:
        Thread(target=server.serve_forever).start()
        port = server.server_address[1]
        kafka = real_kafka.Broker("fake", port, AdminClient({"bootstrap.servers": server.address}))
        case = check_kafka.Case("2", "", kafka, tmp_path, Random(1))

        last = check_kafka.write_after(case, "topic", mute, ["refused"])

        server.shutdown()
    assert case.problems == []
    assert case.notes == [
        "topic: the producer stopped with 1 records left, after ['refused'], and a new one took "
        "its place"
    ]
    written = b"".join(server.batches)
    assert (last in written, b"lost" in written) == (True, False)


def test_a_wrong_client_is_refused(tmp_path: Path) -> None:
    """
    Each mistake is seen by its case, on a broker of its own, four at a time.

    Args:
        tmp_path (Path): Where the clients go.
    """

    def seen(mistake: str) -> list[str]:
        """
        Run its case with the client that makes it.

        Args:
            mistake (str): Which one, by its name.

        Returns:
            list[str]: What the case found wrong.
        """
        name, right, wrong = MISTAKES[mistake]
        assert PROGRAM.count(right) == 1, right
        program = write(tmp_path / mistake.replace(" ", "-"), PROGRAM.replace(right, wrong))
        with real_kafka.broker(mistake.replace(" ", "-")) as kafka:
            return check_kafka.play(program, name, kafka).problems

    with ThreadPoolExecutor(4) as pool:
        problems = dict(zip(MISTAKES, pool.map(seen, MISTAKES), strict=True))

    assert [mistake for mistake, found in problems.items() if not found] == []


def test_a_broker_that_does_not_start(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    The error has the state of the container and the end of its log, which are gone after it.

    Args:
        monkeypatch (pytest.MonkeyPatch): Makes the wait short, and a setting wrong.
    """
    usual = real_kafka.settings
    monkeypatch.setattr(real_kafka, "START_LIMIT_S", 5.0)
    monkeypatch.setattr(
        real_kafka, "settings", lambda *given: usual(*given) | {"PROCESS_ROLES": "nobody"}
    )

    with pytest.raises(KafkaException) as caught, real_kafka.broker("broken"):
        pass

    (note,) = caught.value.__notes__
    assert '"Status":"exited"' in note
    assert "Invalid value nobody for configuration process.roles" in note
