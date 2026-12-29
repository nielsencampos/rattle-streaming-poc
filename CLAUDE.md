# CLAUDE.md

Rules for AI assistants, and people, who work on this project. Read [docs/plan.md](docs/plan.md) and the [decisions](docs/adr/README.md) first: they say what to build and why. To start a session, paste [docs/session-prompt.md](docs/session-prompt.md).

## Rules

- Nothing goes straight to `main`. One branch and one small pull request per change. Only the maintainer approves merges and tags.
- Code, commits, pull requests and docs in English. Every doc, except this one, also in pt-BR and es-419, in the same commit.
- A docstring in every file, class and function. Short functions.
- In `rattle/`, no recursion whose depth comes from the input: write a loop with an invariant. A recursion with a small fixed bound, such as the one of a varint, may stay. The proofs say that the code never panics, but a program may still run out of stack (Rattle's THREAT_MODEL.md): that is only tests and the reading of the code.
- In `rattle/`, at most 100 characters a line, as in the Python. `.rt` files as `rattle_format` lays them out, and `.antt` files as `antt fmt` does, where it can read them; break the rest by hand. Layout never changes what the code says.
- In Rattle, the `///` of each public function says, in plain English and without the contract's symbols, what it takes, what it gives, when it fails and with which error, and what happens to `input` or `out`, also after an error, so that someone who does not read AnTT can check it. It says nothing that the contract does not prove, unless it says so.
- Every function in Rattle, Go and Python has a comment, also the internal ones, the helper programs and the tests. What it takes, what it gives and how it fails go in `Args:`, `Returns:` and `Raises:`, in blocks, with the content indented by 4 spaces, as in the Python docstrings. It has only the blocks that apply to it: one that takes nothing, gives nothing and cannot fail has no block, only a sentence or two. The names in `Args:` are the ones of the function, all of them, in the same order. These do not count: `self`, the `cls` of Python, in Go the ones of `testing`, and the ones with no name. A function that only makes an error for another one to give has it in `Returns:`. In Rattle, a public function that cannot fail says `Nothing.` in `Raises:`.
- Who changes a function changes its comment in the same pull request, in the three languages.
- In Python, what a generator gives goes in `Yields:`. `check_comments.py` compares the blocks of the Python with its functions, and `scan_rattle.py` the ones of Rattle.
- What has no such name in Python gets a block of its own, such as `System calls:` and `Not proved:`. The example is `rattle/tremor_kafka/client/src/connection.rt`.
- A comment in `go/` has the same layout: its first sentence starts with the name of the function, for `go doc`, and the spaces are the ones of `gofmt`.
- Never `latest`: images by tag and digest, packages by exact version, actions by commit SHA, runners by version.
- No secret and no private email in files, commits or pull requests, and no name of an AI model in files. The `Co-Authored-By` line of a commit may have it. Passwords live only in `.env`.
- Never build SQL from strings.
- A new table, view or column needs its `COMMENT ON` and its place in `docs/data-model.md`, in the three languages. Tests compare them.
- The message changes in five places at once: `message.py`, `testdata/message-v1.json`, `docs/message-format.md`, the Rattle code and the Go code.
- The reasons to refuse a record, and their order, change together in `docs/message-format.md`, `testdata/records-v1.json` and the three consumers.
- The settings and the log sentences of the consumers change together in `docs/consumer.md`, `.env.example`, `testdata/settings-v1.json` (the settings) and the three consumers.
- The tools of the MCP servers, their SQL, their answers and their sentences change together in `docs/mcp.md`, `testdata/mcp-v1/`, its copies in `python/src/tremor_mcp/contract/`, `go/internal/mcpserver/contract/`, `rattle/mcp/src/contract/` and, of `tools.json` only, `rattle/json/src/`, and the servers that exist.
- A migration that is on `main` never changes: write a new one.
- `docs/plan.md` changes only in the maintainer's planning session. Its translations follow it.
- Before a pull request: the ADRs, the journal of the phase and `docs/architecture.md`, then `/ponytail-review`. At the end of a phase, `/ponytail-audit`. They only report.
- Add to `scripts/text_check.toml` only what LanguageTool gets wrong, never a real error.
- Whoever makes, moves or deletes a folder of the first two levels, or a file that is in the tree of `docs/architecture.md`, updates the tree in the same pull request, in the three languages. `check_docs.py` compares it with the files in Git.
- `site/` shows the texts where they are. A doc never gets anything only for the site: what does not work there is fixed in `site/prepare.mjs`. The home page, `site/home.md`, says what is done and what is proved: update it at the end of each phase. In `site/package.json`, `overrides` forces the `css-select` and `css-what` that have security fixes: it leaves when `svgo` asks for them by itself.
- A new CI job goes in the `needs` of `ci-ok`.
- New tests, checks and CI steps run in parallel as much as they can, from the start: each with its own container, port and folder, and waiting for an event, not for a fixed time. The specification says which cannot, and why. Those that measure time run alone.

## Commands

In `python/`, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync                                                          # install, exactly as in uv.lock
uv run playwright install --only-shell chromium                  # the browser of the tests, once
uv run ruff check --config pyproject.toml . ../scripts ../notebooks           # lint (add --fix to correct)
uv run ruff format --config pyproject.toml . ../scripts ../notebooks          # format (CI adds --check)
uv run mypy                                                      # types, strict
uv run pytest --cov                                              # tests, needs Docker, Go and a browser, fails under 95%
uv run codespell --toml pyproject.toml ..                        # spelling of everything in English
uv run python ../scripts/check_docs.py                           # links and equal structure
uv run python ../scripts/check_comments.py                       # no comment or block missing in the Python, nor with other names
uv run python ../scripts/scan_rattle.py                          # no hole, axiom or skipped proof in rattle/
uv run python ../scripts/capture_kafka.py --port 9092 --out /tmp/capture   # bytes of a real Kafka; copy the new ones to testdata/
uv run python ../scripts/capture_postgres.py --out /tmp/capture   # the same for PostgreSQL, in a container of its own; needs Docker
uv run python ../scripts/capture_session.py --out /tmp/capture   # what it answers to each step of our session; needs Docker
uv run python ../scripts/capture_scram.py --out /tmp/capture   # a login with an example password; it changes each time; needs Docker
uv run python ../scripts/capture_mcp.py --out /tmp/capture   # what the official MCP clients of Python and Go write; needs Go
uv run python ../scripts/capture_answers.py --out /tmp/capture   # what our MCP servers in Python and Go answer to them; needs Docker and Go
uv run python ../scripts/rattle_testdata.py                      # copy them to the tests of rattle/, after a capture; the sentences of docs/consumer.md and the tools of the MCP servers too, after a change there
uv run --env-file ../.env alembic upgrade head                   # the tables, on the local PostgreSQL
uv run --env-file ../.env produce --once                         # read the feeds and publish, once
uv run --env-file ../.env show-messages --last 5                 # what is in the topic
uv run --env-file ../.env consume                                # the consumer in Python, until Ctrl+C
uv run python ../scripts/compare_consumers.py --consumer python='uv run consume'    # what each consumer leaves, compared; one --consumer for each; needs Docker
uv run --env-file ../.env mcp-server                             # the MCP server in Python; an assistant starts it (docs/mcp.md)
uv run python ../scripts/compare_mcp.py --server python='uv run mcp-server'    # what each MCP server answers, compared; one --server for each; needs Docker
uv run python ../scripts/capture_feed.py                         # another week of the USGS for it, only on purpose: it changes testdata/feed-week.json
uv run python ../scripts/capture_catalog.py --until 2026-12-28    # the whole catalog of the USGS, for the rehearsal, once: it goes to .cache/catalog/
uv run --env-file ../.env python ../scripts/rehearse.py ../.cache/catalog/catalog-2026-12-28.jsonl.gz --keep --out /tmp/rehearsal    # the rehearsal of Phase 7, with the public images and nothing else running; it leaves its own PostgreSQL there; needs Docker
uv run python ../scripts/rehearse_mcp.py CONTAINER --server python='uv run mcp-server' --out /tmp/rehearsal-mcp    # the rehearsal of Phase 6 with no AI, in the PostgreSQL that the one above left, which it stops and starts; one --server for each; nothing else running
uv run --group notebook jupyter lab ../notebooks/rehearsal-phase-6.ipynb    # its tables and times again, with pandas; it only reads
uv run --group notebook jupyter lab ../notebooks/measurements-phase-7.ipynb    # the same for the nine runs of Phase 7; with CHARTS=../docs/images before it, it saves the charts of the article
../scripts/languagetool.sh --background                          # needs Java 17+, downloads once
uv run python ../scripts/check_text.py                           # grammar in the three languages
```

From the root, with the Go of [`go.mod`](go/go.mod):

```bash
scripts/check_go.sh                         # format, lint, rules and tests of go/, fails under 95%; needs Docker and uv
gofmt -w go                                 # format
cd go && (set -a; . ../.env; go run ./cmd/consume)    # the consumer in Go, until Ctrl+C
cd go && go build -o ../.cache/mcp-server-go ./cmd/mcp-server    # the MCP server in Go; an assistant starts it (docs/mcp.md)
cd python && uv run python ../scripts/compare_mcp.py --server go=../.cache/mcp-server-go    # what it answers, compared with the contract; needs Docker
cd go && go test -fuzz FuzzDecode -fuzztime 30s ./internal/event    # messages changed at random
```

In `site/`, with the Node of [`package.json`](site/package.json):

```bash
npm ci                                      # install, exactly as in package-lock.json
npm run dev                                 # the site on this computer: it prints the address
npm run build                               # the site as it is published, in dist/
cd ../python && uv run python ../scripts/check_site.py    # its links and diagrams, after the build
```

`npm run dev` copies the texts when it starts. After changing one, start it again.

In `rattle/`, on the machine that has the compiler ([`MODULE.bazel`](rattle/MODULE.bazel) says how to point to it):

```bash
bazel run //here:here.dev                               # what is left to prove, in seconds, with no verdict
bazel build //here                                      # the verdict: only this one counts
python3 ../scripts/check_here.py bazel-bin/here/here    # the proved program against a real network
bazel build //tremor_kafka/client/probe                 # one request of the Kafka client, for the next line
python3 ../scripts/check_client.py bazel-bin/tremor_kafka/client/probe/probe    # against a fake server; needs strace
bazel build //tremor_kafka/client/opener                # what opens a connection and asks, for the next line
python3 ../scripts/check_connect.py bazel-bin/tremor_kafka/client/opener/opener    # fake broker; needs strace and gdb
bazel build //tremor_kafka/client/reader                # a program that reads into a file, for the next line
python3 ../scripts/check_run.py bazel-bin/tremor_kafka/client/reader/reader    # the loop, killed at any point; needs strace and gdb
cd ../python && uv run python ../scripts/check_kafka.py ../rattle/bazel-bin/tremor_kafka/client/reader/reader    # the same program against real Kafkas of its own; needs Docker
bazel build //tremor_pg/client/saver                    # a program that saves batches in PostgreSQL, for the next lines
cd ../python && uv run python ../scripts/check_save.py ../rattle/bazel-bin/tremor_pg/client/saver/saver    # a fake server that cuts it at each byte; needs strace
cd ../python && uv run python ../scripts/check_login.py ../rattle/bazel-bin/tremor_pg/client/saver/saver    # the same, with a password and a server that lies; needs strace
cd ../python && uv run python ../scripts/check_postgres.py ../rattle/bazel-bin/tremor_pg/client/saver/saver    # a real PostgreSQL of its own; needs Docker
cd ../python && uv run python ../scripts/check_kills.py ../rattle/bazel-bin/tremor_pg/client/saver/saver    # the program and a real PostgreSQL killed in the middle of batches; needs Docker and strace
bazel build //consumer/keeper                           # a program that saves parts of the topic, for the next lines
cd ../python && uv run python ../scripts/check_sql.py ../rattle/bazel-bin/consumer/keeper/keeper    # the SQL of the consumer, in real PostgreSQLs of its own; needs Docker
cd ../python && uv run python ../scripts/check_try.py ../rattle/bazel-bin/consumer/keeper/keeper    # one try to save a part, with a bad network and SIGTERM, 8 s for all of it; needs Docker
bazel build //consumer/program:consume                   # the consumer, for the next lines
(set -a; . ../.env; bazel-bin/consumer/program/consume)    # the consumer in Rattle, until Ctrl+C
cd ../python && uv run python ../scripts/check_consumer.py ../rattle/bazel-bin/consumer/program/consume    # its log, its waits and SIGTERM, with servers of its own; needs Docker
cd ../python && uv run python ../scripts/check_outages.py ../rattle/bazel-bin/consumer/program/consume    # the program and its servers, killed, stopped and frozen; needs Docker
cd ../python && uv run python ../scripts/check_stops.py ../rattle/bazel-bin/consumer/program/consume    # why it stops, two at once, a full log and long waits; needs Docker
cd ../python && uv run python ../scripts/measure_consumer.py ../rattle/bazel-bin/consumer/program/consume    # its speed and its memory, alone, in 4 minutes; needs Docker
bazel build //mcp/program:mcp_server                    # the MCP server, for the next lines and for an assistant (docs/mcp.md)
cd ../python && uv run python ../scripts/check_mcp.py ../rattle/bazel-bin/mcp/program/mcp_server    # its input, its output, its ends and its memory; needs Docker
cd ../python && uv run python ../scripts/compare_mcp.py --server rattle=../rattle/bazel-bin/mcp/program/mcp_server    # what it answers, compared with the contract; needs Docker
bazel build //log/teller                                # a program that writes log lines, for the next line
python3 ../scripts/check_log.py bazel-bin/log/teller/teller    # with a full pipe, a closed one and a full disk; needs strace
../scripts/check_rattle.sh                              # proves everything, prints the summary for the PR
bazel run @rattle//tools/format/cli:rattle_format -- "$PWD"/wire/src/*.rt    # lay out .rt files in place
RATTLE/build/cargo/release/antt fmt wire/specs/Lib.antt  # lay out a .antt; RATTLE is local.bazelrc's folder
```

The skills `rattle` and `antt` come from Rattle's repository, unchanged, under Apache 2.0.
