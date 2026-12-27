# Data model

**English** · [Português (Brasil)](data-model.pt-BR.md) · [Español (Latinoamérica)](data-model.es-419.md)

What each table and each column of the database is for, with the types and the rules. A test compares this page with the real database, so it cannot get old in silence.

The migrations in `python/migrations/` create everything here, and nothing else changes a table. Each description also lives in the database, in English: `\d+ earthquakes` in psql shows it. The consumer is Phase 5 of the [plan](plan.md): until then, the tables are empty.

- **Can be empty** says whether the column takes `NULL`, and what `NULL` means there.
- **Times** are in UTC. PostgreSQL shows them in the time zone of your session. The consumer refuses a time before the year 1 or after the year 9999 ([ADR 39](adr/0039-what-is-refused-and-what-stops.md)): the database does not check it.
- **Nobody deletes a row.** Only the owner of the tables could.

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"

    earthquakes {
        text event_id PK
        timestamptz updated_at
        text superseded_by
    }
    earthquake_revisions {
        text event_id PK
        timestamptz updated_at PK
        timestamptz published_at
        timestamptz ingested_at
    }
    rejected_events {
        text topic PK
        integer partition_id PK
        bigint record_offset PK
    }
    consumer_offsets {
        text topic PK
        integer partition_id PK
        bigint next_offset
        bigint last_record_offset
        bigint last_record_time_ms
        bytea last_record_key
    }
```

## `earthquakes`

One row per earthquake, with the latest version that the USGS published. The consumer writes it. A row changes when a newer version arrives, or when another id takes its place. An event that the USGS deletes stays here, since the feed does not tell.

| Column | Type | Can be empty | Default | Limits and unit | Comes from | What it is |
|---|---|---|---|---|---|---|
| `event_id` | `text` | No | - | - | USGS, `id` | USGS id of the event, the preferred one when it was read. Also the key of the Kafka message. Primary key. The consumer accepts from 1 to 255 bytes, and the database does not check it. |
| `occurred_at` | `timestamptz` | No | - | UTC | USGS, `time` | When the earthquake happened, in UTC. |
| `updated_at` | `timestamptz` | No | - | UTC | USGS, `updated` | When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse. |
| `latitude` | `numeric(8,6)` | No | - | `-90` to `90` degrees, 6 decimal places | USGS, `coordinates` | Latitude of the epicenter in decimal degrees (WGS84). Negative is south. The producer rounds it. |
| `longitude` | `numeric(9,6)` | No | - | `-180` to `180` degrees, 6 decimal places | USGS, `coordinates` | Longitude of the epicenter in decimal degrees (WGS84). Negative is west. The producer rounds it. |
| `depth_km` | `numeric(7,3)` | No | - | `-10` to `1000` km, 3 decimal places | USGS, `coordinates` | Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano. The producer rounds it to the meter. An event with no depth is refused, and goes to `rejected_events`. |
| `magnitude` | `numeric(4,2)` | No | - | `-3` to `10`, 2 decimal places | USGS, `mag` | Magnitude that the USGS considers official. Very small earthquakes have a negative one. An event with no magnitude is refused, and goes to `rejected_events`. |
| `magnitude_type` | `text` | Yes: the USGS gives none | - | - | USGS, `magType` | Method used to calculate the magnitude, such as `ml`, `md` or `mww`. Null when the USGS gives none. |
| `event_type` | `text` | No | - | - | USGS, `type` | Kind of seismic event, such as `earthquake`, `quarry blast` or `explosion`. |
| `status` | `text` | No | - | - | USGS, `status` | Review state given by the USGS: `automatic` (not checked by a person) or `reviewed`. |
| `network` | `text` | No | - | - | USGS, `net` | Code of the seismic network that is the preferred source, such as `us`, `ak` or `nc`. |
| `place` | `text` | Yes: the USGS gives none | - | - | USGS, `place` | Text that describes a place near the event. Null when the USGS gives none. |
| `superseded_by` | `text` | Yes: this row is current | - | - | Consumer | Id that replaced this one, when the USGS changed the preferred id. Null while this row is current. It is null again if the row becomes the current one again. The latest `updated_at` is the current one, and in a tie, the smallest id, byte by byte ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.md)). It is not a foreign key: see the end of the page. |

## `current_earthquakes`

The earthquakes without the rows whose id was replaced: one row per event. Questions start here. An event may show up twice if one of its ids arrives alone, before a message links it to the others. It is a view: it keeps nothing, and always shows what is in `earthquakes`. It has the same columns, except `superseded_by`, which would always be empty.

## `earthquake_revisions`

One row per version of an event that the consumer read, to show how its magnitude changed. The consumer writes it with the event. A row never changes. A version that came and went between two readings of the feed is not here.

| Column | Type | Can be empty | Default | Limits and unit | Comes from | What it is |
|---|---|---|---|---|---|---|
| `event_id` | `text` | No | - | - | USGS, `id` | USGS id that the event had in this version. |
| `updated_at` | `timestamptz` | No | - | UTC | USGS, `updated` | When the USGS published this version, in UTC. |
| `magnitude` | `numeric(4,2)` | No | - | 2 decimal places | USGS, `mag` | Magnitude in this version. The limits are checked only in `earthquakes`, which gets the same event. |
| `status` | `text` | No | - | - | USGS, `status` | Review state in this version: `automatic` or `reviewed`. |
| `published_at` | `timestamptz` | No | - | UTC | Kafka, the time of the record | When the producer sent this version to Kafka, in UTC. It is the time that the record carries. If the same version comes again, the first one stays. |
| `ingested_at` | `timestamptz` | No | `now()` | UTC | PostgreSQL | When the transaction that saved this version started, in UTC. From `published_at` to here, the delay belongs to Kafka and the consumer; before that, to the feed and the producer. |

## `rejected_events`

One row per Kafka record that the validator refused, kept so that nothing disappears in silence. The consumer writes it, in the transaction that moves the offset. A row never changes.

| Column | Type | Can be empty | Default | Limits and unit | Comes from | What it is |
|---|---|---|---|---|---|---|
| `topic` | `text` | No | - | - | Kafka | Kafka topic of the record. |
| `partition_id` | `integer` | No | - | - | Kafka | Partition of the topic. |
| `record_offset` | `bigint` | No | - | - | Kafka | Offset of the record in the partition. With the topic and the partition, it identifies the record. |
| `reason` | `text` | No | - | - | Consumer | Why it was refused, such as a missing magnitude or a latitude out of range. It is one of a [fixed list of texts](message-format.md#what-a-consumer-refuses-and-in-which-order), and never has a part of the message. |
| `payload` | `bytea` | No | - | Bytes | Kafka | Value of the record, byte for byte as it came from Kafka. It has no bytes if the record has no value. |
| `rejected_at` | `timestamptz` | No | `now()` | UTC | PostgreSQL | When the transaction that refused it started, in UTC. It is when the consumer read it, not when the USGS published it. |

## `consumer_offsets`

Where the consumer resumes in each partition. It changes in the same transaction as the events. The MCP user cannot read it. One row per partition, and there is one partition.

| Column | Type | Can be empty | Default | Limits and unit | Comes from | What it is |
|---|---|---|---|---|---|---|
| `topic` | `text` | No | - | - | Kafka | Kafka topic. |
| `partition_id` | `integer` | No | - | - | Kafka | Partition of the topic. |
| `next_offset` | `bigint` | No | - | - | Consumer | Offset of the next record to read: every record before it is already saved or refused. The consumer changes it only if it is still the one it started from. |
| `last_record_offset` | `bigint` | No | - | - | Kafka | Offset of the last record before `next_offset`, saved or refused. When the consumer starts, it reads that record again, to know that the log is the same. See [ADR 41](adr/0041-the-consumer-recognizes-the-log.md). |
| `last_record_time_ms` | `bigint` | Yes: the record has no time | - | Milliseconds since 1970 | Kafka | Time of the last record, in milliseconds since 1970, as it came from Kafka. Null when the record has none. It is a number because a refused record may have a time that `timestamptz` does not take. |
| `last_record_key` | `bytea` | Yes: the record has no key | - | Bytes | Kafka | Key of the last record, byte for byte as it came from Kafka. Null when the record has none. The key of a refused record may not be a text. |

**Where `next_offset` goes.** It is always the offset of the last record of the part plus 1, also in the last part of a response. Kafka may say that the next offset is a larger one, when there is nothing between the two to read, and that one does not go to the database. The three consumers do the same, and `next_offset` is always `last_record_offset` plus 1. The database refuses any other row, with `CHECK (next_offset = last_record_offset + 1)` ([ADR 60](adr/0060-the-two-offsets-follow-each-other.md)).

## `alembic_version`

One row, with the last migration that ran. Only Alembic uses it. It changes with each migration.

| Column | Type | Can be empty | Default | Limits and unit | Comes from | What it is |
|---|---|---|---|---|---|---|
| `version_num` | `character varying(32)` | No | - | - | Alembic | Id of the migration, such as 0001. |

## Who may do what

`tremor_owner` owns the tables and runs the migrations. The other two have only what is here:

| Table or view | `tremor_consumer` | `tremor_mcp` |
|---|---|---|
| `earthquakes` | `SELECT`, `INSERT`, `UPDATE` | `SELECT` |
| `current_earthquakes` | No access | `SELECT` |
| `earthquake_revisions` | `SELECT`, `INSERT` | `SELECT` |
| `rejected_events` | `INSERT` | `SELECT` |
| `consumer_offsets` | `SELECT`, `INSERT`, `UPDATE` | No access |
| `alembic_version` | No access | No access |

- **The consumer reads what it writes** because an `INSERT` with `ON CONFLICT` looks for the row first.
- **The MCP user** is in read-only mode, and each query stops after 5 seconds. A session could turn both off, but it would still have only `SELECT`.
- **The consumer** always runs its commands with general plans, `plan_cache_mode = force_generic_plan` ([ADR 62](adr/0062-general-plans-for-the-consumers.md)). It is a setting of `create-users.sql`, for the comparison of the consumers.
- **The superuser** of the image, `postgres`, only creates these three, with their settings.

A database made before ADR 62 does not have the setting of the consumer. This gives it, from the root of the project, for the connections that open after it:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_PASSWORD psql -U postgres -c "ALTER ROLE tremor_consumer SET plan_cache_mode = force_generic_plan"'
```

This checks it, and has to answer `force_generic_plan`:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_CONSUMER_PASSWORD psql -U tremor_consumer -d tremor -Atc "SHOW plan_cache_mode"'
```

## Indexes and keys

| Index | On | Why |
|---|---|---|
| `earthquakes_pkey` | `earthquakes (event_id)` | Primary key. Finds the event that a new version changes. |
| `earthquakes_superseded_by_idx` | `earthquakes (superseded_by) WHERE (superseded_by IS NOT NULL)` | Finds the rows that point to an id, for each event ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.md)). It has only the rows whose id was replaced. |
| `earthquake_revisions_pkey` | `earthquake_revisions (event_id, updated_at)` | Primary key. The same version twice is one row. |
| `rejected_events_pkey` | `rejected_events (topic, partition_id, record_offset)` | Primary key. The same record is never refused twice. |
| `consumer_offsets_pkey` | `consumer_offsets (topic, partition_id)` | Primary key. One place to resume in each partition. |
| `alembic_version_pkc` | `alembic_version (version_num)` | Primary key, made by Alembic. |

There are no other indexes: the tables are small, and one is added when a query shows that it needs it. There are no foreign keys either. The consumer saves each version together with its event, and an old id only points to a row that is already there ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.md)). The database does not check either.
