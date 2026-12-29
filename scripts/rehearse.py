"""The rehearsal of Phase 7: runs the public images of the three consumers, one at a time, with the
whole catalog of the USGS, measures each one and compares what they leave.

There is one Kafka, with the topic full before, and one PostgreSQL, with a schema for each run. The
administrator says which schema `tremor_consumer` uses, so the programs do not change. PostgreSQL
starts again before each run. Each consumer has two processors for itself, and the servers have
others. All of them use the network of the machine, and listen only on 127.0.0.1.

The load is the file of `capture_catalog.py`, and its SHA-256 has to be in
`measurements/catalog.sha256`. The logs and the numbers go to `measurements/phase-5/rehearsal/`,
which has to be empty, and nobody edits them. Nothing else may run on the machine. Needs Docker, on
Linux. In `python/`:

    uv run python ../scripts/rehearse.py ../.cache/catalog/catalog-2026-12-28.jsonl.gz

It leaves with 1 if a consumer stops, if its log has something strange or does not have the count of
its tables, if a record of the topic is in no table, or if the tables are not equal. No speed makes
it fail. With `--keep`, PostgreSQL stays there with all the tables, and the script says how to look
at them. The passwords are the ones of `.env`, if it gets them, and random ones if not.
"""

import argparse
import contextlib
import csv
import gzip
import hashlib
import http.client
import json
import os
import platform
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.sql import SQL, Identifier

from compare_consumers import SHOWN, TIMES_OF_SAVING, Failed, connect, run
from doc_files import ROOT
from real_kafka import COMPOSE, Broker, Raw, broker, docker, free_ports
from tremor_producer.feed import parse

OUT = ROOT / "measurements" / "phase-5" / "rehearsal"
SUMS = ROOT / "measurements" / "catalog.sha256"
REGISTRY = "ghcr.io/nielsencampos/tremor-consumer-"
# The public images, in the order of the runs. In Phase 5 it was Go, Python and Rattle.
IMAGES = {
    "rattle": f"{REGISTRY}rattle:phase6-pre-rehearsal"
    "@sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7",
    "python": f"{REGISTRY}python:phase6-pre-rehearsal"
    "@sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71",
    "go": f"{REGISTRY}go:phase6-pre-rehearsal"
    "@sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f",
}
TOPIC = "earthquakes"
MEMORY = "16g"
# The time of the first record, in ms since 1970. Each one after it is 1 ms later, so the time that
# the tables keep says which record it was.
FIRST_TIME = 1_700_000_000_000
BATCH = 500
# How often it is measured, and how long the offset may stand still.
EACH_S, STILL_S = 1.0, 120.0
PLAN = "force_generic_plan"


# ---- The machine


def split_processors() -> tuple[str, str]:
    """
    Chooses the processors of the consumer: one thread of each of the last two cores. The other
    threads of those cores stay idle. With fewer than three cores, they are the last two threads.

    Returns:
        tuple[str, str]: The ones of the consumer and the ones of the servers, as Docker wants them.
    """
    mine, cores = sorted(os.sched_getaffinity(0)), dict[str, list[int]]()
    for one in mine:
        file = Path(f"/sys/devices/system/cpu/cpu{one}/topology/thread_siblings_list")
        cores.setdefault(file.read_text() if file.exists() else str(one), []).append(one)
    last = list(cores.values())[-2:]
    if len(cores) > 2:
        chosen, busy = [one[0] for one in last], {one for core in last for one in core}
    else:
        chosen, busy = mine[-2:], set(mine[-2:])
    others = [one for one in mine if one not in busy]
    return ",".join(map(str, chosen)), ",".join(map(str, others or mine))


def machine() -> dict[str, Any]:
    """
    Describes the computer, without its name.

    Returns:
        dict[str, Any]: The processor, the memory, the versions, and how busy it is now.

    Raises:
        RuntimeError: As in `docker`.
    """
    model = re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())
    memory = re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text())
    return {
        "processor": model[1] if model else platform.machine(),
        "threads": os.cpu_count(),
        "memory_kib": int(memory[1]) if memory else None,
        "kernel": platform.release(),
        "docker": docker("version", "--format", "{{.Server.Version}}").strip(),
        "load_before": os.getloadavg()[0],
    }


class DockerSocket(http.client.HTTPConnection):
    """A connection to Docker, which gives more exact numbers than its command."""

    def connect(self) -> None:
        """
        Connects.

        Raises:
            OSError: If Docker is not there.
        """
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect("/var/run/docker.sock")


def used(container: str) -> tuple[int, int]:
    """
    Asks Docker what a container has used since it started.

    Args:
        container (str): Its name.

    Returns:
        tuple[int, int]: The time of processor, in ns, and the bytes written to disk.

    Raises:
        OSError: If Docker does not answer.
        KeyError: If the container is not running.
    """
    with contextlib.closing(DockerSocket("localhost", timeout=30)) as line:
        line.request("GET", f"/containers/{container}/stats?stream=false&one-shot=true")
        found = json.loads(line.getresponse().read())
    disk = found["blkio_stats"]["io_service_bytes_recursive"] or []
    written = sum(one["value"] for one in disk if one["op"].lower() == "write")
    return found["cpu_stats"]["cpu_usage"]["total_usage"], written


def peak_memory(process: int) -> int:
    """
    Reads the most memory that a process had.

    Args:
        process (int): Its number.

    Returns:
        int: The memory, in KiB.

    Raises:
        OSError: If the process is not there.
        IndexError: If it has just ended.
    """
    status = Path(f"/proc/{process}/status").read_text(encoding="utf-8")
    return int(re.findall(r"VmHWM:\s+(\d+)", status)[0])


# ---- The load


def check_sum(catalog: Path, sums: Path) -> str:
    """
    Checks that the catalog is the one of the repository.

    Args:
        catalog (Path): The file.
        sums (Path): What the repository has, as `sha256sum` writes it.

    Returns:
        str: The SHA-256.

    Raises:
        Failed: If it is another one, or if the repository does not have this file.
    """
    with catalog.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    wanted = dict(line.split()[::-1] for line in sums.read_text(encoding="utf-8").splitlines())
    if wanted.get(catalog.name) != found:
        raise Failed(f"{catalog.name} has the SHA-256 {found}, which is not in {sums.name}")
    return found


def fill(kafka: Broker, catalog: Path) -> tuple[int, int]:
    """
    Makes the topic, and writes the message of every event of the catalog, in its order.

    Args:
        kafka (Broker): The broker.
        catalog (Path): The file.

    Returns:
        tuple[int, int]: How many records the topic has, and how many events were malformed.

    Raises:
        ValueError: As in `parse`.
        RuntimeError: As in `Broker.together`.
        ConnectionError: As in `Broker.together`.
    """
    kafka.topic(TOPIC, compression_type="uncompressed")
    count = malformed = 0
    with gzip.open(catalog) as answers:
        for answer in answers:
            records, bad = parse(answer)
            malformed += bad
            raw: list[Raw] = [
                (FIRST_TIME + number, one.event_id.encode(), one.value)
                for number, one in enumerate(records, count)
            ]
            for start in range(0, len(raw), BATCH):
                kafka.together(TOPIC, raw[start : start + BATCH])
            count += len(raw)
            print(f"\r{count} records in the topic", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    return count, malformed


# ---- PostgreSQL


@dataclass
class Database:
    """The PostgreSQL of all the runs."""

    name: str
    port: str
    passwords: dict[str, str]
    stays: bool = False  # after the end

    def admin(self) -> psycopg.Connection:
        """
        Connects as the administrator, as soon as PostgreSQL is ready.

        Returns:
            psycopg.Connection: The connection, where each command is saved by itself.

        Raises:
            psycopg.OperationalError: As in `connect`.
        """
        return connect(self.port, self.passwords["POSTGRES_ADMIN_PASSWORD"], "postgres")

    def prepare(self, schema: str) -> None:
        """
        Makes a schema with the tables of the project, and gives it to the user of the consumers.
        Then PostgreSQL starts again.

        Args:
            schema (str): Its name.

        Raises:
            Failed: If the user of the consumers would not get the plans of ADR 62.
            RuntimeError: As in `run` and `docker`.
            psycopg.OperationalError: As in `connect`.
        """
        name = Identifier(schema)
        with self.admin() as admin:
            admin.execute(SQL("CREATE SCHEMA {} AUTHORIZATION tremor_owner").format(name))
            admin.execute(SQL("GRANT USAGE ON SCHEMA {} TO tremor_consumer").format(name))
            admin.execute(SQL("ALTER ROLE tremor_consumer SET search_path = {}").format(name))
        where = {"PGOPTIONS": f"-c search_path={schema}", "TREMOR_POSTGRES_PORT": self.port}
        run(sys.executable, "-m", "alembic", "upgrade", "head", **self.passwords, **where)
        docker("restart", self.name)
        password = self.passwords["POSTGRES_CONSUMER_PASSWORD"]
        with connect(self.port, password, "tremor_consumer") as consumer:
            found = [
                (consumer.execute(ask).fetchone() or ("",))[0]
                for ask in ("SHOW plan_cache_mode", "SHOW search_path")
            ]
        if found != [PLAN, schema]:
            raise Failed(f"tremor_consumer has {found}, and not {[PLAN, schema]}")

    def tidy(self, schema: str) -> None:
        """
        Does now what PostgreSQL would do later by itself, in the middle of the next run.

        Args:
            schema (str): The schema of the run that ended.

        Raises:
            psycopg.OperationalError: As in `connect`.
        """
        with self.admin() as admin:
            for table in tables(admin, schema):
                admin.execute(SQL("VACUUM ANALYZE {}").format(Identifier(schema, table)))
            admin.execute("CHECKPOINT")


@contextlib.contextmanager
def database(processors: str) -> Iterator[Database]:
    """
    Starts an empty PostgreSQL, with the image and the users of the project, and takes it away at
    the end, unless somebody said that it stays.

    Args:
        processors (str): The ones that it may use.

    Yields:
        Database: The database.

    Raises:
        RuntimeError: As in `docker`.
    """
    names = [f"POSTGRES_{user}_PASSWORD" for user in ("ADMIN", "OWNER", "CONSUMER", "MCP")]
    passwords = {name: os.environ.get(name) or secrets.token_urlsafe() for name in names}
    found = re.search(r"image: (postgres:\S+)", COMPOSE.read_text(encoding="utf-8"))
    assert found
    users = COMPOSE.parent / "postgres" / "create-users.sql"
    environment = passwords | {
        "POSTGRES_PASSWORD": passwords["POSTGRES_ADMIN_PASSWORD"],
        "POSTGRES_DB": "tremor",
        "POSTGRES_INITDB_ARGS": "--auth=scram-sha-256",
        "POSTGRES_HOST_AUTH_METHOD": "scram-sha-256",
    }
    made = Database(f"tremor-rehearsal-postgres-{os.getpid()}", str(free_ports(1)[0]), passwords)
    try:
        docker(
            *("run", "--detach", "--name", made.name, "--network=host"),
            f"--cpuset-cpus={processors}",
            *(f"--env={name}={value}" for name, value in environment.items()),
            f"--volume={users}:/docker-entrypoint-initdb.d/create-users.sql:ro",
            *(found[1], "-c", "listen_addresses=127.0.0.1", "-c", f"port={made.port}"),
        )
        yield made
    finally:
        if made.stays:
            ask = (
                f"PGPASSWORD=$POSTGRES_PASSWORD psql -h 127.0.0.1 -p {made.port} -U postgres tremor"
            )
            print(f"PostgreSQL stays on the port {made.port}. To look at the tables:")
            print(f"    docker exec -it {made.name} sh -c '{ask}'")
            print(f"To delete it, with the tables:\n    docker rm -fv {made.name}")
        else:
            docker("rm", "--force", "--volumes", made.name)


def tables(admin: psycopg.Connection, schema: str) -> dict[str, list[str]]:
    """
    Lists the tables of a schema, but the one of Alembic, with the columns that are compared. A new
    one comes too, and nobody has to remember it here.

    Args:
        admin (psycopg.Connection): The connection of the administrator.
        schema (str): The schema.

    Returns:
        dict[str, list[str]]: The columns of each table, but the times of the saving.
    """
    ask = """
    SELECT relname, array_agg(attname::text ORDER BY attnum)
    FROM pg_class JOIN pg_attribute ON attrelid = pg_class.oid AND attnum > 0 AND NOT attisdropped
    WHERE relnamespace = %s::regnamespace AND relkind = 'r' AND relname <> 'alembic_version'
        AND attname <> ALL (%s)
    GROUP BY relname ORDER BY relname
    """
    return dict(admin.execute(ask, (schema, list(TIMES_OF_SAVING))).fetchall())


def lost(admin: psycopg.Connection, schema: str, records: int) -> list[str]:
    """
    Looks for each record of the topic in the tables: it was saved or refused, and only once. Three
    equal tables do not say this, since the three consumers could lose the same record.

    Args:
        admin (psycopg.Connection): The connection of the administrator.
        schema (str): The schema.
        records (int): How many records the topic has.

    Returns:
        list[str]: How many are missing and how many are there with no reason, and the first one.
    """
    ask = SQL("""
    WITH topic AS (SELECT generate_series(0, {records} - 1)::bigint AS record),
    saved AS (
        SELECT (extract(epoch FROM published_at) * 1000)::bigint - {first} AS record
        FROM {revisions}
        UNION ALL SELECT record_offset FROM {rejected}
    )
    SELECT 'in no table', count(*), min(record)
    FROM (SELECT record FROM topic EXCEPT ALL SELECT record FROM saved)
    UNION ALL
    SELECT 'more than once, or not of the topic', count(*), min(record)
    FROM (SELECT record FROM saved EXCEPT ALL SELECT record FROM topic)
    """).format(
        records=records,
        first=FIRST_TIME,
        revisions=Identifier(schema, "earthquake_revisions"),
        rejected=Identifier(schema, "rejected_events"),
    )
    return [
        f"{count} records {what}, the first one with offset {first}"
        for what, count, first in admin.execute(ask)
        if count
    ]


def differences(admin: psycopg.Connection, one: str, other: str) -> list[str]:
    """
    Compares all the rows of two schemas. PostgreSQL does it, since they do not fit in memory here.

    Args:
        admin (psycopg.Connection): The connection of the administrator.
        one (str): A schema.
        other (str): The other schema.

    Returns:
        list[str]: Up to 20 rows of each table that only one of them has.
    """
    ask = SQL("SELECT * FROM (SELECT {c} FROM {a} EXCEPT ALL SELECT {c} FROM {b}) LIMIT {most}")
    found = []
    for table, names in tables(admin, one).items():
        columns = SQL(", ").join(map(Identifier, names))
        for mine, theirs in ((one, other), (other, one)):
            a, b = Identifier(mine, table), Identifier(theirs, table)
            rows = admin.execute(ask.format(c=columns, a=a, b=b, most=SHOWN))
            found += [f"{table}: only in {mine}: {row}" for row in rows]
    return found


# ---- One run


@dataclass
class Log:
    """What the log of a consumer says."""

    batches: int = 0
    records: int = 0
    refused: Counter[str] = field(default_factory=Counter)
    first_saved: float = 0.0  # seconds since 1970, as the next one
    last_saved: float = 0.0
    last_wait: float = 0.0  # seconds between the last two parts, when nothing was being saved
    strange: list[str] = field(default_factory=list)

    def read(self, line: str) -> None:
        """
        Counts one line. What a run with no problem does not have is strange.

        Args:
            line (str): The line.
        """
        if found := re.fullmatch(r"(\S+Z) INFO batch saved: (\d+) records, .* (\d+) ms\n", line):
            now = datetime.fromisoformat(found[1]).timestamp()
            self.last_wait = now - int(found[3]) / 1000 - (self.last_saved or now)
            self.last_saved = now
            self.first_saved = self.first_saved or self.last_saved
            self.batches += 1
            self.records += int(found[2])
        elif found := re.fullmatch(r"\S+Z WARNING refused: offset \d+, (.*)\n", line):
            self.refused[found[1]] += 1
        elif not re.fullmatch(r"\S+Z INFO (started: .*|stopped: a signal asked for it)\n", line):
            self.strange.append(line.rstrip()[:300])


def keep_log(container: str, out: Path) -> Log:
    """
    Copies the whole log of a container to a compressed file, and counts it on the way.

    Args:
        container (str): Its name.
        out (Path): The file.

    Returns:
        Log: What it says.
    """
    said = Log()
    command = ["docker", "logs", container]
    with (
        subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as reader,
        gzip.open(out, "wb") as file,
    ):
        assert reader.stdout is not None
        for line in reader.stdout:
            file.write(line)
            said.read(line.decode(errors="replace"))
    return said


@dataclass
class Run:
    """One consumer, with its schema and its container."""

    consumer: str
    kafka: Broker
    place: Database
    records: int
    processors: str
    out: Path

    @property
    def schema(self) -> str:
        """
        Names its schema, which also names its files.

        Returns:
            str: The name.
        """
        return f"{self.consumer}_1"

    @property
    def container(self) -> str:
        """
        Names its container.

        Returns:
            str: The name.
        """
        return f"tremor-rehearsal-{self.consumer}-{os.getpid()}"

    def start(self) -> None:
        """
        Starts the container. Docker keeps its whole log, whatever the settings of the machine.

        Raises:
            RuntimeError: As in `docker`.
        """
        variables = {
            "POSTGRES_CONSUMER_PASSWORD": self.place.passwords["POSTGRES_CONSUMER_PASSWORD"],
            "TREMOR_POSTGRES_PORT": self.place.port,
            "TREMOR_KAFKA_PORT": self.kafka.port,
        }
        docker(
            *("run", "--detach", "--name", self.container, "--network=host"),
            *(f"--cpuset-cpus={self.processors}", f"--memory={MEMORY}"),
            *("--log-driver=json-file", "--log-opt=max-size=1000g"),
            *(f"--env={name}={value}" for name, value in variables.items()),
            IMAGES[self.consumer],
        )

    def state(self) -> dict[str, Any]:
        """
        Asks Docker about the container.

        Returns:
            dict[str, Any]: What it is doing.

        Raises:
            RuntimeError: As in `docker`.
        """
        found: dict[str, Any] = json.loads(docker("inspect", self.container))[0]["State"]
        return found

    def watch(self, admin: psycopg.Connection) -> dict[str, int]:
        """
        Measures once a second, until all is saved.

        Args:
            admin (psycopg.Connection): The connection of the administrator.

        Returns:
            dict[str, int]: The last measure.

        Raises:
            Failed: If the consumer ends before that, or saves nothing in `STILL_S`.
            OSError: As in `used`.
        """
        ask = SQL("SELECT max(next_offset) FROM {}").format(
            Identifier(self.schema, "consumer_offsets")
        )
        start, process = time.monotonic(), self.state()["Pid"]
        late, saved = start + STILL_S, 0
        with (self.out / f"{self.schema}.csv").open("w", encoding="utf-8", newline="") as file:
            table = csv.writer(file, lineterminator="\n")
            while True:
                offset = (admin.execute(ask).fetchone() or (0,))[0] or 0
                try:
                    now = self.measure(process) | {"offset": offset}
                except (KeyError, IndexError, FileNotFoundError) as error:
                    raise Failed(f"it ended at {offset} of {self.records}") from error
                if not file.tell():
                    table.writerow(["seconds", *now])
                table.writerow([f"{time.monotonic() - start:.2f}", *now.values()])
                if offset >= self.records:
                    return now
                if offset > saved:
                    saved, late = offset, time.monotonic() + STILL_S
                if time.monotonic() > late:
                    raise Failed(f"it stood still at {offset} of {self.records}")
                time.sleep(EACH_S)

    def measure(self, process: int) -> dict[str, int]:
        """
        Measures the consumer and PostgreSQL once, apart from each other.

        Args:
            process (int): The number of the process of the consumer.

        Returns:
            dict[str, int]: The numbers, since each one started.

        Raises:
            OSError: As in `used` and `peak_memory`.
            KeyError: As in `used`.
            IndexError: As in `peak_memory`.
        """
        mine, theirs = used(self.container), used(self.place.name)
        return {
            "cpu_ns": mine[0],
            "written_bytes": mine[1],
            "peak_memory_kib": peak_memory(process),
            "postgres_cpu_ns": theirs[0],
            "postgres_written_bytes": theirs[1],
        }

    def result(self, said: Log, last: dict[str, int], state: dict[str, Any]) -> dict[str, Any]:
        """
        Puts the numbers of the run together. The time goes from the start of the container to the
        last COMMIT. A consumer gathers records for up to 5 seconds, so the last part may have
        waited for more, which never come: that is in the time, and it is also given apart.

        Args:
            said (Log): Its log.
            last (dict[str, int]): The last measure.
            state (dict[str, Any]): How the container was when it started.

        Returns:
            dict[str, Any]: The numbers.
        """
        start = datetime.fromisoformat(state["StartedAt"]).timestamp()
        seconds = said.last_saved - start
        return {
            "seconds": round(seconds, 3),
            "seconds_to_the_first_commit": round(said.first_saved - start, 3),
            "seconds_before_the_last_part": round(max(said.last_wait, 0.0), 3),
            "records_per_second": round(self.records / seconds, 1),
            "cpu_seconds_per_million": round(last["cpu_ns"] / 1e3 / self.records, 3),
            **last,
        }

    def tables(self, admin: psycopg.Connection) -> dict[str, dict[str, int]]:
        """
        Counts what the run left.

        Args:
            admin (psycopg.Connection): The connection of the administrator.

        Returns:
            dict[str, dict[str, int]]: The rows and the bytes of each table, with its indexes.
        """
        found = {}
        for table in tables(admin, self.schema):
            name = Identifier(self.schema, table)
            ask = SQL("SELECT count(*), pg_total_relation_size({}) FROM {}")
            row = admin.execute(ask.format(name.as_string(admin), name)).fetchone()
            assert row
            found[table] = {"rows": row[0], "bytes": row[1]}
        return found

    def go(self) -> dict[str, Any]:
        """
        Runs the consumer until all is saved, stops it, and keeps its log, also if it fails.

        Returns:
            dict[str, Any]: Its numbers, and under `wrong` what is wrong with them.

        Raises:
            Failed: As in `Database.prepare`.
            RuntimeError: As in `docker` and `Database.prepare`.
            OSError: As in `used`.
            psycopg.OperationalError: As in `Database.prepare`.
        """
        self.place.prepare(self.schema)
        result: dict[str, Any] = {"image": IMAGES[self.consumer]}
        wrong, last = list[str](), dict[str, int]()
        try:
            with self.place.admin() as admin:
                wal = (admin.execute("SELECT pg_current_wal_insert_lsn()").fetchone() or ("",))[0]
                before = used(self.place.name)
                self.start()
                state = self.state()
                try:
                    last = self.watch(admin)
                    last["postgres_cpu_ns"] -= before[0]
                    last["postgres_written_bytes"] -= before[1]
                except Failed as error:
                    wrong.append(str(error))
                ask = "SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), %s)::bigint"
                result["wal_bytes"] = (admin.execute(ask, (wal,)).fetchone() or (0,))[0]
                docker("stop", "--time", "30", self.container)
                said = keep_log(self.container, self.out / f"{self.schema}.log.gz")
                result["tables"] = self.tables(admin)
                wrong += lost(admin, self.schema, self.records)
            if last:
                result |= self.result(said, last, state)
            result["exit_code"] = self.state()["ExitCode"]
            result["batches"], result["refused"] = said.batches, dict(said.refused)
            result["wrong"] = wrong + self.wrong(said, result)
        finally:
            with contextlib.suppress(RuntimeError):
                docker("rm", "--force", "--volumes", self.container)
        self.place.tidy(self.schema)
        return result

    def wrong(self, said: Log, result: dict[str, Any]) -> list[str]:
        """
        Compares the log with the tables and with the topic.

        Args:
            said (Log): The log.
            result (dict[str, Any]): The numbers of the run.

        Returns:
            list[str]: What is wrong.
        """
        rejected = result["tables"]["rejected_events"]["rows"]
        pairs = {
            "records in the log": (said.records, self.records),
            "refused ones in the log": (said.refused.total(), rejected),
            "exit code": (result["exit_code"], 0),
        }
        found = [
            f"{name}: {one}, and not {other}"
            for name, (one, other) in pairs.items()
            if one != other
        ]
        return found + [f"strange in the log: {line}" for line in said.strange[:SHOWN]]


# ---- All of it


def rehearse(options: argparse.Namespace) -> dict[str, Any]:
    """
    Fills the topic, runs the three consumers and compares them. The results are written after each
    run, so that a problem in the next one does not lose them.

    Args:
        options (argparse.Namespace): The options of the command line.

    Returns:
        dict[str, Any]: The results.

    Raises:
        Failed: As in `check_sum` and `Run.go`, and if Docker does not count the bytes written.
        KafkaException: As in `broker`.
        RuntimeError: As in `docker` and `Run.go`.
        ConnectionError: As in `fill`.
        ValueError: As in `fill`.
        OSError: As in `Run.go`.
        psycopg.OperationalError: As in `Run.go`.
    """
    catalog, out = options.catalog, options.out
    consumer, servers = split_processors()
    found: dict[str, Any] = {
        "catalog": {"file": catalog.name, "sha256": check_sum(catalog, options.sums)},
        "machine": machine() | {"consumer_processors": consumer, "server_processors": servers},
        "runs": {},
    }

    def keep() -> None:
        """Writes the results as they are now."""
        text = json.dumps(found, indent=1) + "\n"
        (out / "results.json").write_text(text, encoding="utf-8")

    for image in IMAGES.values():
        docker("pull", "--quiet", image)
    with broker("rehearsal", host=True) as kafka, database(servers) as place:
        docker("update", f"--cpuset-cpus={servers}", kafka.name)
        with place.admin():
            # It has just written its files, so zero means that nobody counts.
            found["machine"]["counts_disk"] = used(place.name)[1] > 0
        if not (found["machine"]["counts_disk"] or options.without_disk):
            raise Failed("Docker does not count the bytes written here: see --without-disk")
        records, malformed = fill(kafka, catalog)
        found["catalog"] |= {"records": records, "malformed": malformed}
        place.stays = options.keep
        for name in IMAGES:
            one = Run(name, kafka, place, records, consumer, out)
            found["runs"][one.schema] = one.go()
            keep()
            print(f"{one.schema}: {json.dumps(found['runs'][one.schema], indent=1)}", flush=True)
        first, *others = found["runs"]
        with place.admin() as admin:
            admin.execute("SET work_mem = '1GB'")
            found["differences"] = {
                f"{first} and {other}": differences(admin, first, other) for other in others
            }
        keep()
    return found


def main(arguments: list[str] | None = None) -> int:
    """
    Runs the rehearsal, and says if it passed.

    Args:
        arguments (list[str] | None): The options; None reads the command line.

    Returns:
        int: The exit code: 0, or 1 if something is wrong.

    Raises:
        Failed: As in `rehearse`, and if the folder of the results is not empty.
        KafkaException: As in `rehearse`.
        RuntimeError: As in `rehearse`.
        ConnectionError: As in `rehearse`.
        ValueError: As in `rehearse`.
        OSError: As in `rehearse`.
        psycopg.OperationalError: As in `rehearse`.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--sums", type=Path, default=SUMS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--without-disk", action="store_true", help="where Docker does not count what is written"
    )
    parser.add_argument("--keep", action="store_true", help="leave PostgreSQL there at the end")
    options = parser.parse_args(arguments)
    options.out.mkdir(parents=True, exist_ok=True)
    if any(options.out.iterdir()):
        raise Failed(f"{options.out} has results already, and nobody writes over them")
    found = rehearse(options)
    wrong = [f"{name}: {one}" for name, run in found["runs"].items() for one in run["wrong"]]
    wrong += [f"{pair}: {one}" for pair, rows in found["differences"].items() for one in rows]
    print("\n".join(f"WRONG: {one}" for one in wrong) or "ok: the three left the same tables")
    return 1 if wrong else 0


if __name__ == "__main__":
    # So that a SIGTERM to this program also takes away the containers.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.exit(main())
