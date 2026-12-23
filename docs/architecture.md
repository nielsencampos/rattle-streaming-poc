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

## What exists today

| Part | Written in | Phase | State |
|---|---|---|---|
| Checks of the texts and of the docs | Python | 1 | Ready |
| Kafka, PostgreSQL and the tables | Docker and SQL | 1 | Planned |
| Producer | Python | 1 | Planned |
| Kafka and PostgreSQL clients | Rattle | 2 to 4 | Planned |
| Consumer | Rattle | 5 | Planned |
| MCP server | Python | 6 | Planned |

The reasons for each choice are in the [decisions](adr/README.md), and the order of the work is in the [plan](plan-1.0.md).
