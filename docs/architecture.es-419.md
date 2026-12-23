# Arquitectura

[English](architecture.md) · [Português (Brasil)](architecture.pt-BR.md) · **Español (Latinoamérica)**

Cómo encajan las partes. Esta página crece con cada pull request y dice qué existe y qué es todavía un plan.

## Contexto

```mermaid
flowchart LR
    usgs["USGS<br/>feeds públicos de terremotos"]
    poc["<b>rattle-streaming-poc</b><br/>lee, verifica y guarda los terremotos"]
    assistant["Asistente de IA<br/>pregunta sobre los terremotos"]

    usgs -->|"GeoJSON por HTTPS"| poc
    assistant -->|"MCP, solo lectura"| poc
```

El USGS publica cada terremoto y lo cambia después, cuando una persona lo revisa. El proyecto sigue esos cambios, guarda la versión actual de cada evento y responde preguntas sobre ellos.

## Contenedores

Los dos corren en Docker, solo en esta máquina: ningún puerto queda abierto a la red. `docker/docker-compose.yml` tiene las versiones exactas.

```mermaid
flowchart LR
    usgs["Feeds del USGS"]
    producer["Producer<br/>Python, planeado"]
    kafka[("Kafka 4.4.0<br/>tópico earthquakes")]
    consumer["Consumer<br/>Rattle, planeado"]
    postgres[("PostgreSQL 19.0<br/>base de datos tremor")]
    mcp["Servidor MCP<br/>Python, planeado"]
    migrations["Migrations<br/>Alembic"]

    usgs --> producer --> kafka --> consumer --> postgres
    migrations --> postgres
    postgres --> mcp
```

Kafka tiene un nodo, que es broker y controller, y ninguna contraseña. Nunca crea un tópico por sí solo: un comando crea `earthquakes`, con una partición, sin compresión y sin vencimiento.

## La base de datos

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"
```

Cada programa tiene su propio usuario, con lo que su trabajo necesita y nada más. El offset está en la base de datos, junto a los eventos ([ADR 5](adr/0005-the-offset-lives-with-the-data.es-419.md)).

```mermaid
flowchart LR
    owner(["tremor_owner"])
    consumer(["tremor_consumer"])
    mcp(["tremor_mcp"])
    schema["schema public"]
    events["earthquakes<br/>earthquake_revisions"]
    rejected["rejected_events"]
    offsets["consumer_offsets"]

    owner -->|"crea todo"| schema
    consumer -->|"lee y escribe"| events
    consumer -->|"lee y escribe"| offsets
    consumer -->|"solo agrega"| rejected
    mcp -->|"solo lee"| events
    mcp -->|"solo lee"| rejected
```

El [modelo de datos](data-model.es-419.md) describe cada tabla, columna y permiso.

## Lo que existe hoy

| Parte | Escrita en | Fase | Situación |
|---|---|---|---|
| Verificaciones de los textos y de los docs | Python | 1 | Lista |
| Kafka, PostgreSQL y las tablas | Docker y SQL | 1 | Lista |
| Producer | Python | 1 | Planeada |
| Clientes de Kafka y PostgreSQL | Rattle | 2 a 4 | Planeada |
| Consumer | Rattle | 5 | Planeada |
| Servidor MCP | Python | 6 | Planeada |

Los motivos de cada elección están en las [decisiones](adr/README.es-419.md), y el orden del trabajo está en el [plan](plan-1.0.es-419.md).
