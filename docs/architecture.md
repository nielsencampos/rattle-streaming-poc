# Architecture

**English** · [Português (Brasil)](architecture.pt-BR.md) · [Español (Latinoamérica)](architecture.es-419.md)

How the parts fit together. This page grows with each pull request, and says what exists and what is still a plan.

## Context

```mermaid
flowchart LR
    usgs["USGS<br/>public earthquake feeds"]
    poc["<b>rattle-streaming-poc</b><br/>reads, checks and keeps the earthquakes"]
    assistant["AI assistant<br/>asks about the earthquakes"]

    usgs -->|"GeoJSON over HTTPS"| poc
    assistant -->|"MCP, read-only"| poc
```

The USGS publishes each earthquake and changes it later, when a person reviews it. The project follows those changes, keeps the current version of each event, and answers questions about them.

## Containers

Both run in Docker, on this machine only: no port is open to the network. `docker/docker-compose.yml` has the exact versions.

```mermaid
flowchart LR
    usgs["USGS feeds"]
    producer["Producer<br/>Python, planned"]
    kafka[("Kafka 4.4.0<br/>topic earthquakes")]
    consumer["Consumer<br/>Rattle, planned"]
    postgres[("PostgreSQL 19.0<br/>database tremor")]
    mcp["MCP server<br/>Python, planned"]
    migrations["Migrations<br/>Alembic"]

    usgs --> producer --> kafka --> consumer --> postgres
    migrations --> postgres
    postgres --> mcp
```

Kafka has one node, which is broker and controller, and no password. It never creates a topic by itself: a command creates `earthquakes`, with one partition, no compression and no expiry.

## The database

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"
```

Each program has its own user, with what its job needs and no more. The offset is in the database, next to the events ([ADR 5](adr/0005-the-offset-lives-with-the-data.md)).

```mermaid
flowchart LR
    owner(["tremor_owner"])
    consumer(["tremor_consumer"])
    mcp(["tremor_mcp"])
    schema["schema public"]
    events["earthquakes<br/>earthquake_revisions"]
    rejected["rejected_events"]
    offsets["consumer_offsets"]

    owner -->|"creates everything"| schema
    consumer -->|"reads and writes"| events
    consumer -->|"reads and writes"| offsets
    consumer -->|"only adds"| rejected
    mcp -->|"only reads"| events
    mcp -->|"only reads"| rejected
```

The [data model](data-model.md) describes each table, column and permission.

## What exists today

| Part | Written in | Phase | State |
|---|---|---|---|
| Checks of the texts and of the docs | Python | 1 | Ready |
| Kafka, PostgreSQL and the tables | Docker and SQL | 1 | Ready |
| Producer | Python | 1 | Planned |
| Kafka and PostgreSQL clients | Rattle | 2 to 4 | Planned |
| Consumer | Rattle | 5 | Planned |
| MCP server | Python | 6 | Planned |

The reasons for each choice are in the [decisions](adr/README.md), and the order of the work is in the [plan](plan-1.0.md).
