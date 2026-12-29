# The MCP servers: tools, answers and errors

**English** · [Português (Brasil)](mcp.pt-BR.md) · [Español (Latinoamérica)](mcp.es-419.md)

An AI assistant asks questions about the earthquakes, and a server answers them from PostgreSQL, and never changes anything. There are three servers, in [Rattle](#start-the-one-in-rattle), [Python](#start-the-one-in-python) and [Go](#start-the-one-in-go), and this page is the contract between them.

The examples are in `testdata/mcp-v1/`:

| File | What it has |
|---|---|
| `tools.json` | What each server announces: the instructions, and each tool with its description and its schema |
| `queries/` | The SQL of each tool. Nothing else goes to PostgreSQL as a question. Each one starts with `SELECT`, with its `WITH` inside ([decision 64](adr/0064-postgresql-writes-the-answer.md)) |
| `rows.sql` | Made-up rows, for the examples |
| `cases.json` | Questions over these rows, each one with its values and its answer, or its error |

## The tools

There are seven, all of them only for reading.

| Tool | What it answers |
|---|---|
| `data_freshness` | What time it is in the database, and how recent the data is |
| `earthquake_counts` | How many earthquakes there were, by day or by magnitude |
| `earthquake_revisions` | The versions of an event, the newest first |
| `get_earthquake` | One event, by its ID |
| `largest_earthquakes` | The largest earthquakes of the last days |
| `list_rejected_events` | What the consumer refused, and why |
| `search_earthquakes` | The events in a period, a region and a range of magnitude, the most recent first |

- **Only `earthquake`** counts in `largest_earthquakes` and `earthquake_counts`. `search_earthquakes` brings every kind, also explosions, and says which one each event is.
- **An event whose ID was replaced** only shows up in `get_earthquake` and `earthquake_revisions`, by the old ID. Its `superseded_by` has the new one.
- **The order never depends on luck.** With the same time or the same magnitude, the ID decides, byte by byte.

## What each tool takes

A `null` counts as a missing value. The names are exact, also in the case of the letters. If a name comes twice, the last one counts.

| Argument | In which tool | If it is missing | What it may be |
|---|---|---|---|
| `start` | `earthquake_counts`, `search_earthquakes` | No limit | A time. This moment is included |
| `end` | `earthquake_counts`, `search_earthquakes` | No limit | A time. This moment is not included |
| `min_latitude`, `max_latitude` | `search_earthquakes` | No limit | From -90 to 90 degrees, with at most 6 decimal places |
| `min_longitude`, `max_longitude` | `search_earthquakes` | No limit | From -180 to 180 degrees, with at most 6 decimal places |
| `min_magnitude`, `max_magnitude` | `search_earthquakes` | No limit | From -3 to 10, with at most 2 decimal places |
| `days` | `largest_earthquakes` | 7 | From 1 to 150,000, each one of 24 hours, back from now |
| `event_id` | `get_earthquake`, `earthquake_revisions` | An error | From 1 to 255 bytes, with no character zero |
| `by` | `earthquake_counts` | An error | `day` or `magnitude` |
| `limit` | The tools that give a list, but not `earthquake_counts` | 20 | From 1 to 100 |

- **A time** is a day, `2026-12-28`, which is its first moment, or a moment, `2026-12-28T15:04:05Z`. It is always in UTC. The day has to exist, and the years go from 0001 to 9999.
- **Latitude, longitude and magnitude** are texts, such as `"-23.5"`, with no plus sign, no exponent and no zero in front ([decision 65](adr/0065-each-server-checks-the-values.md)).
- **`days` and `limit`** are JSON numbers written only with digits: `20.0` and `2e1` are refused.
- **By day,** `start` and `end` are needed, with at most 366 days between them. By magnitude, any period is good.
- **The box does not cross 180 degrees of longitude.** For that, search twice.

## The answers

Each answer has one text, with a JSON object in one line. PostgreSQL writes it, so the three servers give the same bytes ([decision 64](adr/0064-postgresql-writes-the-answer.md)).

| Tool | What the object has |
|---|---|
| `search_earthquakes`, `largest_earthquakes` | `earthquakes`, a list, and `more` |
| `get_earthquake` | The event itself, with `superseded_by` |
| `earthquake_revisions` | `revisions`, a list, and `more`. Each one has `updated_at`, `magnitude`, `status`, `published_at` and `ingested_at` |
| `earthquake_counts` by day | `counts`, with `day` and `count` in each item, and `total` |
| `earthquake_counts` by magnitude | `counts`, with `magnitude_from`, `magnitude_below` and `count` in each item, and `total` |
| `list_rejected_events` | `rejected_events`, a list, and `more`. Each one has `topic`, `partition`, `offset`, `reason`, `payload_bytes` and `rejected_at` |
| `data_freshness` | `now`, `last_occurred_at`, `last_updated_at` and `last_ingested_at`. The last three are `null` if the tables are empty |

- **`more`** says whether there were others beyond the limit.
- **Times** are in UTC, with milliseconds, such as `2026-12-28T15:04:05.000Z`. What is smaller than a millisecond is cut.
- **Magnitude, depth, latitude and longitude** are texts with all their digits, such as `"7.40"`. The columns are explained in the [data model](data-model.md).
- **A day or a range of magnitude with no earthquake** is not in the list of counts.
- **The content of a refused record never goes out,** only its size. It comes from outside, and could try to give orders to the assistant.
- **The place and the other texts of an event** also come from outside, from the USGS. The instructions of the server say that they are data, and never orders. That is a request to the assistant, and not a guarantee.
- **An answer of more than 1 MiB** does not go out. An [error](#when-postgresql-fails) goes in its place.

## When a value is wrong

The answer is an error of the tool, with one of these sentences, and nothing goes to PostgreSQL. No sentence repeats what came in.

| Sentence | When |
|---|---|
| `unknown argument: TOOL takes only NAMES` | A name that the tool does not have. `NAMES` is the list of the ones it has. For `data_freshness` the end is `takes none` |
| `start must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | `start` is not a time |
| `end must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | The same, for `end` |
| `min_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | It does not follow the rule |
| `max_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | The same |
| `min_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | The same |
| `max_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | The same |
| `min_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | The same |
| `max_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | The same |
| `days must be a whole number from 1 to 150000` | The same |
| `event_id is missing` | There is none, or it is `null` |
| `event_id must be a text from 1 to 255 bytes, with no character zero` | It does not follow the rule |
| `by is missing` | There is none, or it is `null` |
| `by must be day or magnitude` | It is another thing |
| `limit must be a whole number from 1 to 100` | It does not follow the rule |
| `start and end are needed to count by day` | One of them is missing |
| `start must be before end` | They are the same, or the other way round |
| `start and end must have at most 366 days between them to count by day` | The period is longer |
| `min_latitude must not be above max_latitude` | They are the other way round |
| `min_longitude must not be above max_longitude: for a box that crosses 180 degrees, search twice` | The same |
| `min_magnitude must not be above max_magnitude` | The same |

**Only the first problem gives the sentence.** First comes a name that the tool does not have. Then each value, in the order of `tools.json`. Then the values that do not agree with each other, in the order of the table above.

**An event that does not exist** also gives an error, `there is no event with this event_id`, in `get_earthquake` and `earthquake_revisions`. Here PostgreSQL was asked. A search that finds nothing is not an error: its list is empty.

## When PostgreSQL fails

It is an error of the tool too. The assistant gets only one of these sentences, and the detail goes to the log ([decision 66](adr/0066-a-question-is-repeated-once.md)).

| Sentence | When |
|---|---|
| `the database did not answer: try again in a moment` | It is not there, it is starting or stopping, it has no room for one more connection, the time is over, or it gave another error that passes by itself ([decision 30](adr/0030-which-errors-of-postgresql-pass.md)), such as a full disk |
| `the question took more than 5 seconds: ask for less, such as a shorter period` | PostgreSQL stopped the question, at its limit for this user |
| `the answer is too large: ask for fewer with limit` | It has more than 1 MiB |
| `the database gave an error: the log of the server says which one` | Any other, such as a wrong password or a table that is missing |

- **The server connects at the first question,** and keeps the connection for the next ones. It starts, and says which tools it has, even without PostgreSQL.
- **If the connection falls,** the server opens another and repeats the question once. Reading twice changes nothing.
- **It waits** up to 5 seconds for a connection, and up to 10 for an answer.
- **Up to 5 servers** may be connected at the same time, which is the limit of `tremor_mcp`. Each open assistant starts one.

## The protocol

The assistant starts the server as a program, and the two talk through its standard input and output, with one JSON object in each line, in UTF-8. The three servers answer two versions of MCP: `2026-07-28`, in which each request says its version, and `2025-11-25`, which starts with `initialize`.

| Request | Version | Answer |
|---|---|---|
| `server/discover` | 2026-07-28 | The versions, the instructions and what the server has |
| `initialize` | 2025-11-25 | The same, for that version |
| `ping` | 2025-11-25 | An empty result |
| `tools/list` | Both | All the tools, in one page |
| `tools/call` | Both | One text, and `isError` if it is an error of the tool |

What is wrong with the request itself, and not with a value, is an error of the protocol:

| Code | When |
|---|---|
| `-32601` | A method that the server does not have |
| `-32602` | A tool that does not exist, `arguments` that is not an object, or a request of `2026-07-28` with no `io.modelcontextprotocol/clientCapabilities` in its `_meta` |
| `-32022` | A version of the protocol that the server does not speak, in the form of `2026-07-28` |

**Answers may come in another order.** The `id` says which request each one belongs to.

**When nobody reads the answers** after the end of the input, the server leaves with code 0. The one in Go does it 5 seconds after the end. The ones in Rattle and Python do it after 5 seconds in a row with no room for the next piece. So a server that was left behind does not keep one of the 5 connections. If the output is a terminal, and not a pipe or a socket as in an assistant, the ones in Rattle and Python may never leave, and the one in Rattle not even with a `SIGTERM`.

**What may be different in each server,** since it comes from the library of each language, or from how the server is made:

- The name of the server and its version, the order of the keys, and the fields about cache and about what the server announces beyond the tools.
- The words of an error of the protocol. Only its code is the same.
- What happens with a line that is not JSON or not UTF-8, several requests in one line, a request before `initialize`, and a line of more than 64 KiB. No server may send anything to PostgreSQL because of them, nor stop answering good requests for more than that. The one in Go skips these lines in silence, but gives an error to a request before `initialize`.
- What happens with half of a pair of `\u` escapes, such as `\ud800` alone, which is no character. For the ones in Rattle and Python, the line is not JSON: the first gives no answer, and the second gives an error. The one in Go reads another character in its place, and goes on.
- What happens when a table is missing. The one in Rattle prepares all its questions when it connects, so any question gives the error, also one that does not use that table. In the ones in Python and Go, only the questions that use it do.
- What happens to the requests that came just before the end of the input. The one in Rattle does not ask PostgreSQL anything after the end, but if the input is a file it answers everything ([decision 72](adr/0072-when-the-mcp-server-in-rattle-leaves.md)). It gives the answers that are ready to who still reads them. The ones in Python and Go may leave without some of them, even so.

## Settings and log

The settings are environment variables, checked in this order. An empty one counts as missing.

| Variable | Default | What it is |
|---|---|---|
| `POSTGRES_MCP_PASSWORD` | none | The password of `tremor_mcp`, only with printable ASCII |
| `TREMOR_POSTGRES_PORT` | `5432` | The port of PostgreSQL on this computer, with the [rule of the consumers](consumer.md#settings) |

The address is always `127.0.0.1`, and the database is `tremor`.

The standard output belongs to the protocol, so the log goes to the standard error, one line for each thing, written as in [decision 45](adr/0045-one-line-that-may-be-lost.md). The words in capitals change.

| Level | Sentence | When |
|---|---|---|
| `INFO` | `started: waiting for questions` | The settings are good |
| `INFO` | `answered: TOOL, MS ms` | PostgreSQL answered, also that an event does not exist. The time includes the wait for other questions. In the one in Rattle, which answers one line at a time, it starts when the server takes the line |
| `WARNING` | `refused: TOOL, SENTENCE` | A wrong value, or an answer that is too large. The sentence is the one that the assistant got |
| `WARNING` | `connection lost: asking again` | Before the only repetition |
| `WARNING` | `LINES log lines lost` | Lines that found no room, counted as in the [consumers](consumer.md#lines-that-were-lost) |
| `ERROR` | `failed: TOOL, PostgreSQL CODE: WHY` | A question that failed. `CODE` and `WHY` are as in the [consumers](consumer.md#why-it-stopped) |
| `INFO` | `stopped: the input ended` | The assistant closed it. The code of the program is 0 |
| `INFO` | `stopped: a signal asked for it` | SIGTERM or SIGINT. The code is 0 |
| `ERROR` | `stopped: WHY` | A wrong setting, with the [sentence of the consumers](consumer.md#why-it-stopped) and the name of the variable. The code is 1 |
| `ERROR` | `broke: KIND at PLACE` | An error that nobody expected, as in the [consumers](consumer.md#why-it-stopped). In a question, the assistant gets the code `-32603`, and the server goes on |

The one in Rattle never sends `-32603` nor writes `broke`: it is proved that it does not panic. It leaves with code 1, and no line, if its standard input, output or error is closed when it starts, or if Linux refuses what it needs to listen to the signals and to the end of the input ([decision 72](adr/0072-when-the-mcp-server-in-rattle-leaves.md)).

No line has the password, a value that the assistant sent, or an answer.

## Start the one in Python

The assistant starts it, so what it needs is the command. Many assistants read it from a file such as this one, with the folder of the project in the place of `PROJECT`:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "uv",
      "args": ["run", "--directory", "PROJECT/python", "--env-file", "../.env", "mcp-server"]
    }
  }
}
```

PostgreSQL has to be running, with the [tables](../README.md#run-it). The password comes from `.env`, and never goes in this file. It takes less than a second to start.

## Start the one in Go

It is built once, in `go/`:

```bash
go build -o ../.cache/mcp-server-go ./cmd/mcp-server
```

The program reads only environment variables, so `sh` gives it the ones of `.env`:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "sh",
      "args": ["-c", "set -a; . 'PROJECT/.env'; exec 'PROJECT/.cache/mcp-server-go'"]
    }
  }
}
```

PostgreSQL has to be running here too.

## Start the one in Rattle

It is built in `rattle/`, on the machine that has the compiler. Any other machine uses its [image](#start-one-in-a-container). To build it:

```bash
bazel build //mcp/program:mcp_server
cp -f bazel-bin/mcp/program/mcp_server ../.cache/mcp-server-rattle
```

The assistant starts it as the one in Go:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "sh",
      "args": ["-c", "set -a; . 'PROJECT/.env'; exec 'PROJECT/.cache/mcp-server-rattle'"]
    }
  }
}
```

PostgreSQL has to be running here too.

## Start one in a container

The three also have an image: `mcp-go`, `mcp-python` and `mcp-rattle`. It is built once, from the root of the project. For the one in Python, only the name changes:

```bash
docker compose --env-file .env -f docker/docker-compose.yml build mcp-go
```

The one in Rattle has a command of its own, on the machine that has the compiler, as the [one of the consumer](consumer.md#in-a-container). Anybody else downloads the public one, and gives it the name that Compose looks for:

```bash
docker pull ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal tremor-mcp-rattle:phase-6
```

Compose takes the password from `.env`, and the assistant starts a new container each time:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "docker",
      "args": [
        "compose", "--progress=quiet", "--env-file", "PROJECT/.env",
        "-f", "PROJECT/docker/docker-compose.yml", "run", "--rm", "--no-TTY", "mcp-go"
      ]
    }
  }
}
```

The container goes away when the assistant closes the server, and also if both are killed. Compose checks the settings before the server, so an empty password or a wrong port gives its sentences, and not the ones of the [table](#settings-and-log). After a `SIGTERM`, Compose leaves with code 130, and the end of the log may not come out.
