# Modelo de datos

[English](data-model.md) · [Português (Brasil)](data-model.pt-BR.md) · **Español (Latinoamérica)**

Para qué sirve cada tabla y cada columna de la base de datos, con los tipos y las reglas. Una prueba compara esta página con la base de datos real, así que no envejece en silencio.

Las migrations en `python/migrations/` crean todo lo que está aquí, y nada más cambia una tabla. Cada descripción también vive en la base de datos, en inglés: `\d+ earthquakes` en psql la muestra. El consumer llega en la Fase 5 del [plan](plan.es-419.md): hasta entonces, las tablas están vacías.

- **Puede quedar vacía** dice si la columna acepta `NULL` y qué significa `NULL` ahí.
- **Las fechas y horas** están en UTC. PostgreSQL las muestra en la zona horaria de tu sesión. El consumer rechaza una hora anterior al año 1 o posterior al año 9999 ([ADR 39](adr/0039-what-is-refused-and-what-stops.es-419.md)): la base de datos no lo verifica.
- **Nadie elimina una fila.** Solo el dueño de las tablas podría.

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

Una fila por terremoto, con la última versión que publicó el USGS. La escribe el consumer. Una fila cambia cuando llega una versión más nueva o cuando otro ID toma su lugar. Un evento que el USGS elimina sigue aquí, ya que el feed no avisa.

| Columna | Tipo | Puede quedar vacía | Valor predeterminado | Límites y unidad | De dónde viene | Qué es |
|---|---|---|---|---|---|---|
| `event_id` | `text` | No | - | - | USGS, `id` | ID del evento en el USGS, el preferido cuando se leyó. También es la clave del mensaje en Kafka. Clave primaria. El consumer acepta de 1 a 255 bytes, y la base de datos no lo verifica. |
| `occurred_at` | `timestamptz` | No | - | UTC | USGS, `time` | Cuándo ocurrió el terremoto, en UTC. |
| `updated_at` | `timestamptz` | No | - | UTC | USGS, `updated` | Cuándo cambió el USGS este evento por última vez, en UTC. Una versión más nueva reemplaza a la anterior, nunca al revés. |
| `latitude` | `numeric(8,6)` | No | - | De `-90` a `90` grados, 6 decimales | USGS, `coordinates` | Latitud del epicentro en grados decimales (WGS84). Negativa es al sur. El producer la redondea. |
| `longitude` | `numeric(9,6)` | No | - | De `-180` a `180` grados, 6 decimales | USGS, `coordinates` | Longitud del epicentro en grados decimales (WGS84). Negativa es al oeste. El producer la redondea. |
| `depth_km` | `numeric(7,3)` | No | - | De `-10` a `1000` km, 3 decimales | USGS, `coordinates` | Profundidad del evento en kilómetros. Negativa es por encima del nivel de referencia, como dentro de un volcán. El producer la redondea al metro. Un evento sin profundidad se rechaza y va a `rejected_events`. |
| `magnitude` | `numeric(4,2)` | No | - | De `-3` a `10`, 2 decimales | USGS, `mag` | Magnitud que el USGS considera oficial. Los terremotos muy pequeños tienen una negativa. Un evento sin magnitud se rechaza y va a `rejected_events`. |
| `magnitude_type` | `text` | Sí: el USGS no lo informa | - | - | USGS, `magType` | Método usado para calcular la magnitud, como `ml`, `md` o `mww`. Nulo cuando el USGS no lo informa. |
| `event_type` | `text` | No | - | - | USGS, `type` | Tipo de evento sísmico, como `earthquake` (terremoto), `quarry blast` (voladura en cantera) o `explosion` (explosión). |
| `status` | `text` | No | - | - | USGS, `status` | Estado de la revisión que informa el USGS: `automatic` (nadie lo verificó) o `reviewed` (revisado). |
| `network` | `text` | No | - | - | USGS, `net` | Código de la red sísmica que es la fuente preferida, como `us`, `ak` o `nc`. |
| `place` | `text` | Sí: el USGS no lo informa | - | - | USGS, `place` | Texto que describe un lugar cerca del evento. Nulo cuando el USGS no lo informa. |
| `superseded_by` | `text` | Sí: esta fila es la actual | - | - | Consumer | ID que reemplazó a este, cuando el USGS cambió el ID preferido. Nulo mientras esta fila es la actual. Queda nulo otra vez si vuelve a serlo. La actual es la de `updated_at` más reciente y, en un empate, la de menor ID, byte por byte ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.es-419.md)). No es una clave foránea: mira el final de la página. |

## `current_earthquakes`

Los terremotos sin las filas cuyo ID fue reemplazado: una fila por evento. Las preguntas empiezan aquí. Un evento puede aparecer dos veces si uno de sus ID llega solo, antes de que un mensaje lo vincule con los otros. Es una vista: no guarda nada y siempre muestra lo que está en `earthquakes`. Tiene las mismas columnas, menos `superseded_by`, que siempre estaría vacía.

## `earthquake_revisions`

Una fila por versión de un evento que leyó el consumer, para mostrar cómo cambió la magnitud. La escribe el consumer, con el evento. Una fila nunca cambia. Una versión que vino y se fue entre dos lecturas del feed no está aquí.

| Columna | Tipo | Puede quedar vacía | Valor predeterminado | Límites y unidad | De dónde viene | Qué es |
|---|---|---|---|---|---|---|
| `event_id` | `text` | No | - | - | USGS, `id` | ID del USGS que tenía el evento en esta versión. |
| `updated_at` | `timestamptz` | No | - | UTC | USGS, `updated` | Cuándo publicó el USGS esta versión, en UTC. |
| `magnitude` | `numeric(4,2)` | No | - | 2 decimales | USGS, `mag` | Magnitud en esta versión. Los límites se verifican solo en `earthquakes`, que recibe el mismo evento. |
| `status` | `text` | No | - | - | USGS, `status` | Estado de la revisión en esta versión: `automatic` o `reviewed`. |
| `published_at` | `timestamptz` | No | - | UTC | Kafka, la hora del registro | Cuándo envió el producer a Kafka esta versión, en UTC. Es la hora que trae el registro. Si la misma versión viene otra vez, queda la primera. |
| `ingested_at` | `timestamptz` | No | `now()` | UTC | PostgreSQL | Cuándo empezó la transacción que guardó esta versión, en UTC. Desde `published_at` hasta aquí, la demora es de Kafka y del consumer; antes de eso, del feed y del producer. |

## `rejected_events`

Una fila por registro de Kafka que rechazó el validador, guardada para que nada desaparezca en silencio. La escribe el consumer, en la transacción que avanza el offset. Una fila nunca cambia.

| Columna | Tipo | Puede quedar vacía | Valor predeterminado | Límites y unidad | De dónde viene | Qué es |
|---|---|---|---|---|---|---|
| `topic` | `text` | No | - | - | Kafka | Tópico del registro en Kafka. |
| `partition_id` | `integer` | No | - | - | Kafka | Partición del tópico. |
| `record_offset` | `bigint` | No | - | - | Kafka | Offset del registro en la partición. Con el tópico y la partición, identifica el registro. |
| `reason` | `text` | No | - | - | Consumer | Por qué se rechazó, como la falta de magnitud o una latitud fuera del límite. Es uno de una [lista fija de textos](message-format.es-419.md#lo-que-rechaza-un-consumer-y-en-qué-orden), y nunca trae una parte del mensaje. |
| `payload` | `bytea` | No | - | Bytes | Kafka | Valor del registro, byte por byte como vino de Kafka. No tiene ningún byte si el registro no tiene valor. |
| `rejected_at` | `timestamptz` | No | `now()` | UTC | PostgreSQL | Cuándo empezó la transacción que lo rechazó, en UTC. Es cuando el consumer lo leyó, no cuando el USGS lo publicó. |

## `consumer_offsets`

Desde dónde continúa el consumer en cada partición. Cambia en la misma transacción que los eventos. El usuario del MCP no puede leerla. Es una fila por partición, y solo hay una partición.

| Columna | Tipo | Puede quedar vacía | Valor predeterminado | Límites y unidad | De dónde viene | Qué es |
|---|---|---|---|---|---|---|
| `topic` | `text` | No | - | - | Kafka | Tópico de Kafka. |
| `partition_id` | `integer` | No | - | - | Kafka | Partición del tópico. |
| `next_offset` | `bigint` | No | - | - | Consumer | Offset del próximo registro por leer: todos los anteriores ya se guardaron o se rechazaron. El consumer lo cambia solo si todavía es el mismo desde el que partió. |
| `last_record_offset` | `bigint` | No | - | - | Kafka | Offset del último registro antes de `next_offset`, guardado o rechazado. Cuando el consumer inicia, lee ese registro otra vez, para saber que el log es el mismo. Consulta el [ADR 41](adr/0041-the-consumer-recognizes-the-log.es-419.md). |
| `last_record_time_ms` | `bigint` | Sí: el registro no tiene hora | - | Milisegundos desde 1970 | Kafka | Hora del último registro, en milisegundos desde 1970, como vino de Kafka. Nula cuando el registro no tiene. Es un número porque un registro rechazado puede tener una hora que `timestamptz` no acepta. |
| `last_record_key` | `bytea` | Sí: el registro no tiene clave | - | Bytes | Kafka | Clave del último registro, byte por byte como vino de Kafka. Nula cuando el registro no tiene. La clave de un registro rechazado puede no ser un texto. |

**A dónde va `next_offset`.** Siempre es el offset del último registro de la parte más 1, también en la última parte de una respuesta. Kafka puede decir que el próximo offset es uno mayor, cuando no hay nada entre los dos para leer, y ese no va a la base de datos. Los tres consumers hacen lo mismo, y `next_offset` siempre es `last_record_offset` más 1. La base de datos rechaza cualquier otra fila, con `CHECK (next_offset = last_record_offset + 1)` ([ADR 60](adr/0060-the-two-offsets-follow-each-other.es-419.md)).

## `alembic_version`

Una fila, con la última migration que corrió. Solo la usa Alembic. Cambia con cada migration.

| Columna | Tipo | Puede quedar vacía | Valor predeterminado | Límites y unidad | De dónde viene | Qué es |
|---|---|---|---|---|---|---|
| `version_num` | `character varying(32)` | No | - | - | Alembic | ID de la migration, como 0001. |

## Quién puede hacer qué

`tremor_owner` es el dueño de las tablas y corre las migrations. Los otros dos tienen solo lo que está aquí:

| Tabla o vista | `tremor_consumer` | `tremor_mcp` |
|---|---|---|
| `earthquakes` | `SELECT`, `INSERT`, `UPDATE` | `SELECT` |
| `current_earthquakes` | Sin acceso | `SELECT` |
| `earthquake_revisions` | `SELECT`, `INSERT` | `SELECT` |
| `rejected_events` | `INSERT` | `SELECT` |
| `consumer_offsets` | `SELECT`, `INSERT`, `UPDATE` | Sin acceso |
| `alembic_version` | Sin acceso | Sin acceso |

- **El consumer lee lo que escribe** porque un `INSERT` con `ON CONFLICT` busca la fila antes.
- **El usuario del MCP** está en modo de solo lectura, y cada consulta se detiene después de 5 segundos. Una sesión podría desactivar ambos, pero seguiría teniendo solo `SELECT`.
- **El consumer** siempre corre sus comandos con planes generales, `plan_cache_mode = force_generic_plan` ([ADR 62](adr/0062-general-plans-for-the-consumers.es-419.md)). Es una configuración de `create-users.sql`, para la comparación de los consumers.
- **El superusuario** de la imagen, `postgres`, solo crea estos tres, con sus configuraciones.

Una base de datos creada antes de la ADR 62 no tiene la configuración del consumer. Esto la pone, desde la raíz del proyecto, y vale para las conexiones que se abren después:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_PASSWORD psql -U postgres -c "ALTER ROLE tremor_consumer SET plan_cache_mode = force_generic_plan"'
```

Esto la verifica, y tiene que responder `force_generic_plan`:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_CONSUMER_PASSWORD psql -U tremor_consumer -d tremor -Atc "SHOW plan_cache_mode"'
```

## Índices y claves

| Índice | En | Por qué |
|---|---|---|
| `earthquakes_pkey` | `earthquakes (event_id)` | Clave primaria. Encuentra el evento que cambia una versión nueva. |
| `earthquakes_superseded_by_idx` | `earthquakes (superseded_by) WHERE (superseded_by IS NOT NULL)` | Encuentra las filas que apuntan a un ID, en cada evento ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.es-419.md)). Tiene solo las filas cuyo ID fue reemplazado. |
| `earthquake_revisions_pkey` | `earthquake_revisions (event_id, updated_at)` | Clave primaria. La misma versión dos veces es una sola fila. |
| `rejected_events_pkey` | `rejected_events (topic, partition_id, record_offset)` | Clave primaria. El mismo registro nunca se rechaza dos veces. |
| `consumer_offsets_pkey` | `consumer_offsets (topic, partition_id)` | Clave primaria. Un solo punto para continuar en cada partición. |
| `alembic_version_pkc` | `alembic_version (version_num)` | Clave primaria, creada por Alembic. |

No hay otros índices: las tablas son pequeñas, y se agrega uno cuando una consulta muestra que lo necesita. Tampoco hay claves foráneas. El consumer guarda cada versión junto con su evento, y un ID antiguo solo apunta a una fila que ya existe ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.es-419.md)). La base de datos no verifica ninguna de las dos cosas.
