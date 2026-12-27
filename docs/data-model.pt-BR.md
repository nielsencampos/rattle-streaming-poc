# Modelo de dados

[English](data-model.md) · **Português (Brasil)** · [Español (Latinoamérica)](data-model.es-419.md)

Para que serve cada tabela e cada coluna do banco, com os tipos e as regras. Um teste compara esta página com o banco de verdade, então ela não envelhece em silêncio.

As migrations em `python/migrations/` criam tudo o que está aqui, e nada mais altera uma tabela. Cada descrição também mora no banco, em inglês: `\d+ earthquakes` no psql mostra. O [consumer](consumer.pt-BR.md) preenche as tabelas: até ele rodar, elas ficam vazias.

- **Pode ficar vazia** diz se a coluna aceita `NULL` e o que o `NULL` significa ali.
- **Os horários** estão em UTC. O PostgreSQL mostra no fuso horário da sua sessão. O consumer recusa um horário antes do ano 1 ou depois do ano 9999 ([ADR 39](adr/0039-what-is-refused-and-what-stops.pt-BR.md)): o banco não confere isso.
- **Ninguém exclui uma linha.** Só o dono das tabelas poderia.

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

Uma linha por terremoto, com a última versão que a USGS publicou. Quem grava é o consumer. Uma linha muda quando chega uma versão mais nova ou quando outro ID toma o lugar dela. Um evento que a USGS exclui continua aqui, já que o feed não avisa.

| Coluna | Tipo | Pode ficar vazia | Padrão | Limites e unidade | De onde vem | O que é |
|---|---|---|---|---|---|---|
| `event_id` | `text` | Não | - | - | USGS, `id` | ID do evento na USGS, o preferido quando foi lido. Também é a chave da mensagem no Kafka. Chave primária. O consumer aceita de 1 a 255 bytes, e o banco não confere isso. |
| `occurred_at` | `timestamptz` | Não | - | UTC | USGS, `time` | Quando o terremoto aconteceu, em UTC. |
| `updated_at` | `timestamptz` | Não | - | UTC | USGS, `updated` | Quando a USGS alterou este evento pela última vez, em UTC. Uma versão mais nova substitui a mais antiga, nunca o contrário. |
| `latitude` | `numeric(8,6)` | Não | - | De `-90` a `90` graus, 6 casas decimais | USGS, `coordinates` | Latitude do epicentro em graus decimais (WGS84). Negativa é ao sul. O producer a arredonda. |
| `longitude` | `numeric(9,6)` | Não | - | De `-180` a `180` graus, 6 casas decimais | USGS, `coordinates` | Longitude do epicentro em graus decimais (WGS84). Negativa é a oeste. O producer a arredonda. |
| `depth_km` | `numeric(7,3)` | Não | - | De `-10` a `1000` km, 3 casas decimais | USGS, `coordinates` | Profundidade do evento em quilômetros. Negativa é acima do nível de referência, como no interior de um vulcão. O producer a arredonda para o metro. Um evento sem profundidade é recusado e vai para `rejected_events`. |
| `magnitude` | `numeric(4,2)` | Não | - | De `-3` a `10`, 2 casas decimais | USGS, `mag` | Magnitude que a USGS considera oficial. Terremotos muito pequenos têm magnitude negativa. Um evento sem magnitude é recusado e vai para `rejected_events`. |
| `magnitude_type` | `text` | Sim: a USGS não informa | - | - | USGS, `magType` | Método usado para calcular a magnitude, como `ml`, `md` ou `mww`. Nulo quando a USGS não informa. |
| `event_type` | `text` | Não | - | - | USGS, `type` | Tipo de evento sísmico, como `earthquake` (terremoto), `quarry blast` (detonação em pedreira) ou `explosion` (explosão). |
| `status` | `text` | Não | - | - | USGS, `status` | Situação da revisão informada pela USGS: `automatic` (nenhuma pessoa conferiu) ou `reviewed` (revisado). |
| `network` | `text` | Não | - | - | USGS, `net` | Código da rede sísmica que é a fonte preferida, como `us`, `ak` ou `nc`. |
| `place` | `text` | Sim: a USGS não informa | - | - | USGS, `place` | Texto que descreve um lugar perto do evento. Nulo quando a USGS não informa. |
| `superseded_by` | `text` | Sim: esta linha é a atual | - | - | Consumer | ID que substituiu este, quando a USGS trocou o ID preferido. Nulo enquanto esta linha é a atual. Fica nulo de novo se ela voltar a ser a atual. A atual é a de `updated_at` mais recente e, no empate, a de menor ID, byte a byte ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.pt-BR.md)). Não é uma chave estrangeira: veja o fim da página. |

## `current_earthquakes`

Os terremotos sem as linhas cujo ID foi trocado: uma linha por evento. As perguntas começam aqui. Um evento pode aparecer duas vezes se um dos IDs dele chegar sozinho, antes que uma mensagem o ligue aos outros. É uma view: não guarda nada e sempre mostra o que está em `earthquakes`. Tem as mesmas colunas, menos `superseded_by`, que estaria sempre vazia.

## `earthquake_revisions`

Uma linha por versão de um evento que o consumer leu, para mostrar como a magnitude mudou. Quem grava é o consumer, com o evento. Uma linha nunca muda. Uma versão que veio e se foi entre duas leituras do feed não está aqui.

| Coluna | Tipo | Pode ficar vazia | Padrão | Limites e unidade | De onde vem | O que é |
|---|---|---|---|---|---|---|
| `event_id` | `text` | Não | - | - | USGS, `id` | ID da USGS que o evento tinha nesta versão. |
| `updated_at` | `timestamptz` | Não | - | UTC | USGS, `updated` | Quando a USGS publicou esta versão, em UTC. |
| `magnitude` | `numeric(4,2)` | Não | - | 2 casas decimais | USGS, `mag` | Magnitude nesta versão. Os limites são conferidos só em `earthquakes`, que recebe o mesmo evento. |
| `status` | `text` | Não | - | - | USGS, `status` | Situação da revisão nesta versão: `automatic` ou `reviewed`. |
| `published_at` | `timestamptz` | Não | - | UTC | Kafka, o horário do registro | Quando o producer enviou esta versão ao Kafka, em UTC. É o horário que o registro traz. Se a mesma versão vier de novo, fica o primeiro. |
| `ingested_at` | `timestamptz` | Não | `now()` | UTC | PostgreSQL | Quando começou a transação que gravou esta versão, em UTC. De `published_at` até aqui, o atraso é do Kafka e do consumer; antes disso, do feed e do producer. |

## `rejected_events`

Uma linha por registro do Kafka que o validador recusou, guardada para nada sumir em silêncio. Quem grava é o consumer, na transação que avança o offset. Uma linha nunca muda.

| Coluna | Tipo | Pode ficar vazia | Padrão | Limites e unidade | De onde vem | O que é |
|---|---|---|---|---|---|---|
| `topic` | `text` | Não | - | - | Kafka | Tópico do registro no Kafka. |
| `partition_id` | `integer` | Não | - | - | Kafka | Partição do tópico. |
| `record_offset` | `bigint` | Não | - | - | Kafka | Offset do registro na partição. Com o tópico e a partição, identifica o registro. |
| `reason` | `text` | Não | - | - | Consumer | Motivo da recusa, como falta de magnitude ou latitude fora do limite. É um de uma [lista fixa de textos](message-format.pt-BR.md#o-que-um-consumer-recusa-e-em-que-ordem), e nunca traz uma parte da mensagem. |
| `payload` | `bytea` | Não | - | Bytes | Kafka | Valor do registro, byte a byte como veio do Kafka. Fica sem nenhum byte se o registro não tem valor. |
| `rejected_at` | `timestamptz` | Não | `now()` | UTC | PostgreSQL | Quando começou a transação que o recusou, em UTC. É quando o consumer o leu, não quando a USGS o publicou. |

## `consumer_offsets`

De onde o consumer continua em cada partição. Muda na mesma transação dos eventos. O usuário do MCP não consegue ler. É uma linha por partição, e só existe uma partição.

| Coluna | Tipo | Pode ficar vazia | Padrão | Limites e unidade | De onde vem | O que é |
|---|---|---|---|---|---|---|
| `topic` | `text` | Não | - | - | Kafka | Tópico do Kafka. |
| `partition_id` | `integer` | Não | - | - | Kafka | Partição do tópico. |
| `next_offset` | `bigint` | Não | - | - | Consumer | Offset do próximo registro a ler: todos os anteriores já foram gravados ou recusados. O consumer só o altera se ele ainda for o mesmo de onde partiu. |
| `last_record_offset` | `bigint` | Não | - | - | Kafka | Offset do último registro antes de `next_offset`, gravado ou recusado. Quando o consumer inicia, ele lê esse registro de novo, para saber que o log é o mesmo. Veja o [ADR 41](adr/0041-the-consumer-recognizes-the-log.pt-BR.md). |
| `last_record_time_ms` | `bigint` | Sim: o registro não tem horário | - | Milissegundos desde 1970 | Kafka | Horário do último registro, em milissegundos desde 1970, como veio do Kafka. Nulo quando o registro não tem. É um número porque um registro recusado pode ter um horário que `timestamptz` não aceita. |
| `last_record_key` | `bytea` | Sim: o registro não tem chave | - | Bytes | Kafka | Chave do último registro, byte a byte como veio do Kafka. Nula quando o registro não tem. A chave de um registro recusado pode não ser um texto. |

**Para onde vai o `next_offset`.** Ele é sempre o offset do último registro da parte mais 1, também na última parte de uma resposta. O Kafka pode dizer que o próximo offset é um maior, quando não há nada entre os dois para ler, e esse não vai para o banco. Os três consumers fazem o mesmo, e o `next_offset` é sempre o `last_record_offset` mais 1. O banco recusa qualquer outra linha, com `CHECK (next_offset = last_record_offset + 1)` ([ADR 60](adr/0060-the-two-offsets-follow-each-other.pt-BR.md)).

## `alembic_version`

Uma linha, com a última migration que rodou. Só o Alembic a usa. Ela muda a cada migration.

| Coluna | Tipo | Pode ficar vazia | Padrão | Limites e unidade | De onde vem | O que é |
|---|---|---|---|---|---|---|
| `version_num` | `character varying(32)` | Não | - | - | Alembic | ID da migration, como 0001. |

## Quem pode fazer o quê

O `tremor_owner` é o dono das tabelas e roda as migrations. Os outros dois têm só o que está aqui:

| Tabela ou view | `tremor_consumer` | `tremor_mcp` |
|---|---|---|
| `earthquakes` | `SELECT`, `INSERT`, `UPDATE` | `SELECT` |
| `current_earthquakes` | Sem acesso | `SELECT` |
| `earthquake_revisions` | `SELECT`, `INSERT` | `SELECT` |
| `rejected_events` | `INSERT` | `SELECT` |
| `consumer_offsets` | `SELECT`, `INSERT`, `UPDATE` | Sem acesso |
| `alembic_version` | Sem acesso | Sem acesso |

- **O consumer lê o que grava** porque um `INSERT` com `ON CONFLICT` procura a linha antes.
- **O usuário do MCP** fica em modo só leitura, e cada consulta para depois de 5 segundos. Uma sessão poderia desligar os dois, mas continuaria só com `SELECT`.
- **O consumer** sempre roda os comandos dele com planos gerais, `plan_cache_mode = force_generic_plan` ([ADR 62](adr/0062-general-plans-for-the-consumers.pt-BR.md)). É uma configuração do `create-users.sql`, para a comparação dos consumers.
- **O superusuário** da imagem, `postgres`, só cria esses três, com as configurações deles.

Um banco criado antes da ADR 62 não tem a configuração do consumer. Isto a coloca, a partir da raiz do projeto, e vale para as conexões abertas depois:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_PASSWORD psql -U postgres -c "ALTER ROLE tremor_consumer SET plan_cache_mode = force_generic_plan"'
```

Isto confere, e tem que responder `force_generic_plan`:

```bash
docker compose --env-file .env -f docker/docker-compose.yml exec postgres sh -c \
  'PGPASSWORD=$POSTGRES_CONSUMER_PASSWORD psql -U tremor_consumer -d tremor -Atc "SHOW plan_cache_mode"'
```

## Índices e chaves

| Índice | Em | Motivo |
|---|---|---|
| `earthquakes_pkey` | `earthquakes (event_id)` | Chave primária. Encontra o evento que uma versão nova altera. |
| `earthquakes_superseded_by_idx` | `earthquakes (superseded_by) WHERE (superseded_by IS NOT NULL)` | Encontra as linhas que apontam para um ID, a cada evento ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.pt-BR.md)). Tem só as linhas cujo ID foi trocado. |
| `earthquake_revisions_pkey` | `earthquake_revisions (event_id, updated_at)` | Chave primária. A mesma versão duas vezes é uma linha só. |
| `rejected_events_pkey` | `rejected_events (topic, partition_id, record_offset)` | Chave primária. O mesmo registro nunca é recusado duas vezes. |
| `consumer_offsets_pkey` | `consumer_offsets (topic, partition_id)` | Chave primária. Um único ponto de retomada em cada partição. |
| `alembic_version_pkc` | `alembic_version (version_num)` | Chave primária, criada pelo Alembic. |

Não há outros índices: as tabelas são pequenas, e um índice entra quando uma consulta mostrar que precisa dele. Também não há chaves estrangeiras. O consumer grava cada versão com o evento dela, e um ID antigo só aponta para uma linha que já existe ([ADR 43](adr/0043-an-old-id-points-to-the-current-one.pt-BR.md)). O banco não confere nenhum dos dois.
