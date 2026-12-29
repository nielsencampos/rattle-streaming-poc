"""
Test Images

The image of each consumer does what decision 44 asks for, in a real container that Compose starts
with the settings of `docker/docker-compose.yml`. The images of the MCP servers answer as
`docs/mcp.md` says. Kafka and PostgreSQL are real too, and each test has its own.
"""

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

import compare_mcp
from check_consumer import END, texts, until
from check_outages import Place
from check_postgres import logs, waits
from check_stops import REFUSED_ENTRY
from check_try import EVENT, LOCKED, WAITS, held
from compare_consumers import Program, postgres
from doc_files import ROOT
from real_kafka import COMPOSE, broker, docker
from rehearse import IMAGES

# The services of Compose, one for each image. A new one goes through every test of its kind.
CONSUMERS = ["consume-go", "consume-python", "consume-rattle"]
MCP_SERVERS = ["mcp-go", "mcp-python", "mcp-rattle"]
consumers = pytest.mark.parametrize("built", CONSUMERS, indirect=True)
mcp_servers = pytest.mark.parametrize("built", MCP_SERVERS, indirect=True)
# What only the machine that has the compiler of Rattle has, as rattle/MODULE.bazel says.
COMPILER = ROOT / "rattle" / "local.bazelrc"
# The public images in Rattle, for the machines with no compiler. They change when rattle/ does.
PUBLISHED = {
    "consume-rattle": IMAGES["rattle"],
    "mcp-rattle": "ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal"
    "@sha256:fdb2b3032b6a60ef5db98a7bcf85ec9e779e1228b2d8208df53f65aaf3692339",
}
# The package of Bazel and the name of the program in each one.
PROGRAMS = {
    "consume-rattle": ("consumer/program", "consume"),
    "mcp-rattle": ("mcp/program", "mcp_server"),
}
# The folders of rattle/ that each program does not use: they change with no new image.
NOT_IN_THE_IMAGE = {
    "consume-rattle": ["json", "mcp", "tremor_mcp"],
    "mcp-rattle": ["consumer", "event", "tremor_kafka"],
}
EXAMPLE = ROOT / ".env.example"
# How long a consumer with nothing to do may take to leave. Docker kills it after 10 seconds.
QUICK_S = 5


@dataclass
class Container:
    """
    A consumer in a container, with servers of its own.
    """

    service: str
    place: Place
    compose: list[str]  # the command of Compose, with its files
    id: str = field(default="", init=False)

    def start(self) -> None:
        """
        Start it as a person does, by the name of its service.

        Raises:
            RuntimeError: As in `docker`.
        """
        docker(*self.compose, "up", "--detach", self.service)
        self.id = docker(*self.compose, "ps", "--all", "--quiet", self.service).strip()

    def state(self) -> dict[str, Any]:
        """
        Ask Docker about it.

        Returns:
            dict[str, Any]: What it is doing now, with how many times Docker started it again.

        Raises:
            RuntimeError: As in `docker`.
        """
        found: dict[str, Any] = json.loads(docker("inspect", self.id))[0]

        return {**found["State"], "Again": found["RestartCount"]}

    def ended(self) -> tuple[str, int, int]:
        """
        Wait until it is not running. Docker decides at that moment if it starts it again, and then
        it is not `exited`.

        Returns:
            tuple[str, int, int]: How it is, its exit code, and how many times Docker started it
                again.

        Raises:
            AssertionError: If it still runs after the limit of `until`.
            RuntimeError: As in `docker`.
        """
        assert until(lambda: not self.state()["Running"] or self.state()["Again"])
        now = self.state()

        return now["Status"], now["ExitCode"], now["Again"]

    def program(self) -> Program:
        """
        Read its log, also from before Docker started it again.

        Returns:
            Program: The log, as the other checks take it. It has no process.
        """
        nobody: Any = None

        return Program(nobody, logs(self.id).splitlines(keepends=True))


@pytest.fixture(scope="module", params=[*CONSUMERS, *MCP_SERVERS])
def built(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[tuple[str, Path]]:
    """
    Build the image of a service, with a name of its own: the one of the project stays as it is.
    The ones in Rattle have a command for that. With no compiler, they are the public ones.

    Args:
        request (pytest.FixtureRequest): Has the name of the service.
        tmp_path_factory (pytest.TempPathFactory): Makes the folder of the file.

    Yields:
        tuple[str, Path]: The service, and a file of Compose that gives it that image.

    Raises:
        RuntimeError: As in `docker`, also if the image does not build.
        CalledProcessError: If the command of the ones in Rattle fails.
    """
    service = str(request.param)
    image = f"tremor-test-{service}:{os.getpid()}"
    file = tmp_path_factory.mktemp(service) / "image.json"
    file.write_text(json.dumps({"services": {service: {"image": image}}}))
    files = ["-f", str(COMPOSE), "-f", str(file)]

    if service not in PUBLISHED:
        docker("compose", "--env-file", str(EXAMPLE), *files, "build", service)
    elif COMPILER.exists():
        subprocess.run(
            [ROOT / "scripts" / "build_rattle_image.sh", service, *files[2:]], check=True
        )
    else:
        docker("pull", "--quiet", PUBLISHED[service])
        docker("tag", PUBLISHED[service], image)

    yield service, file
    docker("image", "rm", image)


@pytest.fixture
def container(built: tuple[str, Path], tmp_path: Path) -> Iterator[Container]:
    """
    Get a consumer ready to start. Its `.env` is the example, with quotes, and the servers of the
    test.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
        tmp_path (Path): Where `.env` goes.

    Yields:
        Container: The container, which was not started yet.

    Raises:
        RuntimeError: As in `docker`, `broker` and `postgres`.
    """
    service, file = built
    name = f"image-{service}"
    with broker(name) as kafka, postgres(name) as (variables, admin):
        place = Place("", variables, admin, kafka, "images")
        env = tmp_path / ".env"
        mine = "".join(f"{key}='{value}'\n" for key, value in place.variables.items())
        env.write_text(EXAMPLE.read_text() + mine)
        files = ["--env-file", str(env), "-f", str(COMPOSE), "-f", str(file)]
        compose = ["compose", "-p", f"tremor-{name}-{os.getpid()}", *files]
        try:
            yield Container(service, place, compose)
        finally:
            docker(*compose, "rm", "--force", "--stop", service)


@consumers
def test_it_saves_and_stops(container: Container) -> None:
    """
    It saves a whole topic, with no rights on the machine. `docker stop` ends it at once, with code
    0, and Docker leaves it so.

    Args:
        container (Container): The consumer.
    """
    place = container.place
    place.fill(3_000)
    container.start()
    assert place.finishes(), container.program().lines
    status = Path(f"/proc/{container.state()['Pid']}/status").read_text()
    users = re.search(r"^Uid:\t(\d+)\t(\d+)\t(\d+)\t(\d+)$", status, re.MULTILINE)
    assert users is not None and "0" not in users.groups()

    start = time.monotonic()
    docker("stop", container.id)
    took = time.monotonic() - start

    assert container.ended() == ("exited", 0, 0)
    assert took < QUICK_S
    place.programs.append(container.program())
    assert texts(place.programs[0])[-1] == END
    assert place.wrong_rows() == []
    assert place.wrong_log() == []


@consumers
def test_a_wrong_password(container: Container) -> None:
    """
    It tries a wrong password once, and leaves with code 0, so Docker does not start it again.

    Args:
        container (Container): The consumer.
    """
    place = container.place
    env = Path(container.compose[container.compose.index("--env-file") + 1])
    env.write_text(env.read_text() + "POSTGRES_CONSUMER_PASSWORD='a-wrong-password'\n")
    container.start()

    assert container.ended() == ("exited", 0, 0)
    assert texts(container.program())[-1].startswith("ERROR stopped: PostgreSQL ")
    # After this line, every try from before is in the log of PostgreSQL.
    place.admin.execute("DO $$ BEGIN RAISE LOG 'all is written'; END $$")
    assert until(lambda: "all is written" in logs(place.postgres))
    assert logs(place.postgres).count(REFUSED_ENTRY) == 1


@consumers
def test_killed(container: Container) -> None:
    """
    The program dies in the middle of a part. Docker starts it again, and it goes on from where the
    last part ended. `docker kill` would not do: for Docker, somebody asked for that end.

    Args:
        container (Container): The consumer.
    """
    place = container.place
    place.fill(1_000)
    container.start()
    assert place.finishes(), container.program().lines
    place.admin.execute(WAITS)
    with held(place.admin, EVENT) as release:
        place.fill(3_000)
        assert waits(place.admin, LOCKED)
        # The process is of another user, so a container with the processes of the machine kills it.
        image = json.loads(docker("inspect", place.postgres))[0]["Config"]["Image"]
        pid, by = str(container.state()["Pid"]), ["--rm", "--pid=host", "--entrypoint=kill"]
        docker("run", *by, image, "-9", pid)
        assert until(lambda: container.state()["Again"] == 1 and container.state()["Running"])
        release()
        assert place.finishes(), container.program().lines

    docker("stop", container.id)
    assert container.ended() == ("exited", 0, 1)
    place.programs.append(container.program())
    started = [line for line in texts(place.programs[0]) if line.startswith("INFO started: ")]
    assert started == [
        "INFO started: topic images, from the start",
        "INFO started: topic images, from offset 1000",
    ]
    assert place.wrong_rows() == []
    assert place.wrong_log() == []


@mcp_servers
def test_the_answers_of_a_server(
    built: tuple[str, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """
    The server is equal to the contract, in its answers, its log and how it leaves. It starts with
    `docker run`, which passes everything on: Compose checks the settings by itself, and after a
    signal it leaves before the server.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
        monkeypatch (pytest.MonkeyPatch): Gives the command line.
        capsys (pytest.CaptureFixture[str]): What the comparison prints.
    """
    service, file = built
    image = json.loads(file.read_text())["services"][service]["image"]
    settings = [f"--env={name}" for name in (compare_mcp.PASSWORD, compare_mcp.PORT)]
    command = shlex.join(["docker", "run", "--rm", "-i", "--network=host", *settings, image])
    monkeypatch.setattr(sys, "argv", ["compare", "--server", f"server={command}"])
    code = compare_mcp.main()

    assert capsys.readouterr().out == "server and what is expected: equal\n"
    assert code == 0


@mcp_servers
def test_an_assistant_that_dies(built: tuple[str, Path]) -> None:
    """
    With the command of `docs/mcp.md`, the server answers, and has no rights on the machine. If the
    assistant and that command are killed, no container stays behind.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
    """
    service, file = built
    project = f"tremor-image-{service}-{os.getpid()}"
    files = ["--env-file", str(EXAMPLE), "-f", str(COMPOSE), "-f", str(file)]
    run = ["docker", "compose", "-p", project, *files, "run", "--rm", "--no-TTY", service]
    mine = ["ps", "--all", "--quiet", "--filter", f"label=com.docker.compose.project={project}"]
    with postgres(f"image-{service}") as (variables, _):
        with compare_mcp.started(shlex.join(run), variables) as server:
            server.greet()
            [id] = docker(*mine).split()
            pid = docker("inspect", "--format={{.State.Pid}}", id).strip()
            status = Path(f"/proc/{pid}/status").read_text()
        # `started` killed the command at its end.
        assert until(lambda: docker(*mine) == "")
    users = re.search(r"^Uid:\t(\d+)\t(\d+)\t(\d+)\t(\d+)$", status, re.MULTILINE)
    assert users is not None and "0" not in users.groups()


def test_no_password_inside(built: tuple[str, Path]) -> None:
    """
    Neither the image nor its history has a password, or the name of the variable of one.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
    """
    service, file = built
    image = json.loads(file.read_text())["services"][service]["image"]
    said = docker("history", "--no-trunc", image) + docker("image", "inspect", image)
    passwords = re.findall(r"^POSTGRES_\w+='(.+)'$", EXAMPLE.read_text(), re.MULTILINE)

    assert len(passwords) == 4
    assert [word for word in [*passwords, "PASSWORD"] if word in said] == []


def modules_of(program: bytes) -> list[tuple[str, str]]:
    """
    Read which modules are in a program in Go.

    Args:
        program (bytes): The program.

    Returns:
        list[tuple[str, str]]: The name and the version of each one.
    """
    found = re.findall(rb"^dep\t(\S+)\t(v\S+)", program, re.MULTILINE)

    return [(name.decode(), version.decode()) for name, version in found]


@pytest.mark.parametrize(
    "built", ["consume-go", "consume-rattle", "mcp-go", "mcp-rattle"], indirect=True
)
def test_licenses(built: tuple[str, Path], tmp_path: Path) -> None:
    """
    The images with only a program also have the licenses of the code of others that is in it: Go
    and each module that the program says that it has, or the library of Rattle and what it took
    from other projects.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
        tmp_path (Path): Where the licenses go, out of the image.
    """
    service, file = built
    image = json.loads(file.read_text())["services"][service]["image"]
    id = docker("create", image).strip()
    docker("cp", f"{id}:/licenses", str(tmp_path))
    program = "mcp-server" if service in MCP_SERVERS else "consume"
    docker("cp", f"{id}:/{program}", str(tmp_path / program))
    docker("rm", id)
    licenses = tmp_path / "licenses"
    found = {str(path.relative_to(licenses)) for path in licenses.rglob("*")}

    if service not in PUBLISHED:
        # Go writes them in each program. `go.mod` has the ones of both.
        modules = modules_of((tmp_path / program).read_bytes())
        assert modules
        expected = {f"go/pkg/mod/{name}@{version}/LICENSE" for name, version in modules}
        expected |= {"usr/local/go/LICENSE"}
    else:
        expected = {"LICENSE", "NOTICE", "library/third_party/mimalloc/LICENSE"}
        expected |= {"library/core/src/third_party/memchr/UNLICENSE"}
    assert expected - found == set()


@pytest.mark.parametrize("built", PUBLISHED, indirect=True)
def test_where_the_program_in_rattle_comes_from(built: tuple[str, Path], tmp_path: Path) -> None:
    """
    The labels have the program that is inside, the commit and the compiler that `check_rattle.sh`
    pins, and a commit of this project with the same `rattle/` as here, but for the folders that the
    program does not use. If the image was built here, that commit is the last one, and the program
    is the one that Bazel made.

    Args:
        built (tuple[str, Path]): The service, and the file with its image.
        tmp_path (Path): Where the program goes, out of the image.
    """
    service, file = built
    image = json.loads(file.read_text())["services"][service]["image"]
    id = docker("create", image).strip()
    package, program = PROGRAMS[service]
    # Only the name inside the image has a hyphen.
    docker("cp", f"{id}:/{program.replace('_', '-')}", str(tmp_path / program))
    docker("rm", id)
    inside = hashlib.sha256((tmp_path / program).read_bytes()).hexdigest()
    script = (ROOT / "scripts" / "check_rattle.sh").read_text()
    pins = dict(re.findall(r"^(COMMIT|COMPILER_SHA256)=(\w+)$", script, re.MULTILINE))
    labels = json.loads(docker("image", "inspect", image))[0]["Config"]["Labels"]
    revision = labels["org.opencontainers.image.revision"]
    git = ["git", "-C", str(ROOT)]

    # Compose adds some of its own.
    assert {name: said for name, said in labels.items() if not name.startswith("com.docker.")} == {
        "org.opencontainers.image.revision": revision,
        "tremor.rattle.revision": pins["COMMIT"],
        "tremor.compiler.sha256": pins["COMPILER_SHA256"],
        "tremor.program.sha256": inside,
        "tremor.proofs": "https://github.com/nielsencampos/rattle-streaming-poc/pull/168",
    }
    paths = ["rattle", *(f":(exclude)rattle/{folder}" for folder in NOT_IN_THE_IMAGE[service])]
    changed = [*git, "diff", "--stat", "--exit-code", revision, "--", *paths]
    seen = subprocess.run(changed, capture_output=True, text=True, check=False)
    assert seen.returncode == 0, f"rattle/ is not the one of the image: {seen.stdout}{seen.stderr}"
    if COMPILER.exists():
        made = ROOT / "rattle" / "bazel-bin" / package / program
        assert inside == hashlib.sha256(made.read_bytes()).hexdigest()
        head = subprocess.run(
            [*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
        assert revision == head.stdout.strip()


@pytest.mark.parametrize("service", PROGRAMS)
def test_the_program_does_not_use_what_is_left_out(service: str) -> None:
    """
    No folder of `NOT_IN_THE_IMAGE` is in the ones that the program is built from. Bazel knows, but
    it needs the compiler, so this follows each `//folder` of the files of Bazel, starting at the
    program. It takes every one of a file, also the ones of other targets: too many, never too few.

    Args:
        service (str): The service of the program.
    """
    found, left = set(), [PROGRAMS[service][0]]
    while left:
        folder = left.pop()
        if folder in found or folder == "visibility":
            continue
        found.add(folder)
        text = (ROOT / "rattle" / folder / "BUILD.bazel").read_text()
        left += re.findall(r'"//([^":]+)', text)

    # The client that both have and what it uses, so the search did follow them.
    assert {"line", "tremor_pg/client", "tremor_pg/codec", "wire"} <= found
    assert not {folder.split("/")[0] for folder in found} & set(NOT_IN_THE_IMAGE[service])


def test_what_it_is_made_of() -> None:
    """
    Every image that a Dockerfile starts from has a tag and a digest, the one of Go has the version
    of `go.mod`, and the one of Python has the version of `.python-version`. Docker gets only the
    files of a list, and none that is hidden, as `.env`. A line with no `!` only takes files away.
    A stage that starts from another one of the same file has no image of its own.
    """
    files = {file.name: file.read_text() for file in COMPOSE.parent.glob("*.Dockerfile")}
    bases = [base for text in files.values() for base in re.findall(r"^FROM (\S+)", text, re.M)]
    stages = [
        name for text in files.values() for name in re.findall(r"^FROM .+ AS (\S+)", text, re.M)
    ]
    version = re.search(r"^go (\S+)$", (ROOT / "go" / "go.mod").read_text(), re.MULTILINE)
    python = (ROOT / "python" / ".python-version").read_text().strip()

    assert version is not None
    for program in ("consumer", "mcp"):
        assert f"FROM golang:{version[1]}-" in files[f"{program}-go.Dockerfile"]
        assert f"FROM python:{python}-" in files[f"{program}-python.Dockerfile"]

    for base in set(bases) - {"scratch", *stages}:
        assert re.fullmatch(r"[\w/]+:[\w.-]+@sha256:[0-9a-f]{64}", base)

    for name in files:
        lines = (COMPOSE.parent / f"{name}.dockerignore").read_text().splitlines()
        first, *others = [line for line in lines if not line.startswith("#")]
        assert first == "*"
        lets_in = [line for line in others if line.startswith("!")]
        assert all(re.fullmatch(r"!\w[^*]*", line) and "/." not in line for line in lets_in)
