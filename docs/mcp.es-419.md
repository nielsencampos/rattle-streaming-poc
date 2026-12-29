# Los servidores MCP: tools, respuestas y errores

[English](mcp.md) · [Português (Brasil)](mcp.pt-BR.md) · **Español (Latinoamérica)**

Un asistente de IA hace preguntas sobre los terremotos, y un servidor responde con lo que está en PostgreSQL, sin cambiar nunca nada. Son tres servidores, en [Rattle](#iniciar-el-de-rattle), [Python](#iniciar-el-de-python) y [Go](#iniciar-el-de-go), y esta página es el contrato entre ellos.

Los ejemplos están en `testdata/mcp-v1/`:

| Archivo | Qué tiene |
|---|---|
| `tools.json` | Lo que cada servidor anuncia: las instrucciones, y cada tool con su descripción y su schema |
| `queries/` | El SQL de cada tool. Ninguna otra pregunta va a PostgreSQL. Cada uno empieza con `SELECT`, con su `WITH` adentro ([decisión 64](adr/0064-postgresql-writes-the-answer.es-419.md)) |
| `rows.sql` | Filas inventadas, para los ejemplos |
| `cases.json` | Preguntas sobre esas filas, cada una con sus valores y su respuesta, o su error |

## Las tools

Son siete, todas solo de lectura.

| Tool | Qué responde |
|---|---|
| `data_freshness` | Qué hora es en la base de datos, y qué tan recientes son los datos |
| `earthquake_counts` | Cuántos terremotos hubo, por día o por magnitud |
| `earthquake_revisions` | Las versiones de un evento, de la más nueva a la más antigua |
| `get_earthquake` | Un evento, por su ID |
| `largest_earthquakes` | Los terremotos más grandes de los últimos días |
| `list_rejected_events` | Lo que el consumer rechazó, y por qué |
| `search_earthquakes` | Los eventos de un período, de una región y de un rango de magnitud, del más reciente al más antiguo |

- **Solo `earthquake`** cuenta en `largest_earthquakes` y `earthquake_counts`. `search_earthquakes` trae todos los tipos, también explosiones, y dice cuál es el de cada evento.
- **Un evento cuyo ID fue cambiado** solo aparece en `get_earthquake` y `earthquake_revisions`, por el ID antiguo. Su `superseded_by` tiene el nuevo.
- **El orden nunca depende de la suerte.** Con la misma fecha o la misma magnitud, decide el ID, byte a byte.

## Lo que recibe cada tool

Un `null` cuenta como un valor ausente. Los nombres son exactos, también en las mayúsculas y minúsculas. Si un nombre viene dos veces, vale el último.

| Argumento | En qué tool | Cuando falta | Qué puede ser |
|---|---|---|---|
| `start` | `earthquake_counts`, `search_earthquakes` | Sin límite | Una fecha. Ese momento está incluido |
| `end` | `earthquake_counts`, `search_earthquakes` | Sin límite | Una fecha. Ese momento no está incluido |
| `min_latitude`, `max_latitude` | `search_earthquakes` | Sin límite | De -90 a 90 grados, con 6 decimales como máximo |
| `min_longitude`, `max_longitude` | `search_earthquakes` | Sin límite | De -180 a 180 grados, con 6 decimales como máximo |
| `min_magnitude`, `max_magnitude` | `search_earthquakes` | Sin límite | De -3 a 10, con 2 decimales como máximo |
| `days` | `largest_earthquakes` | 7 | De 1 a 150.000, cada uno de 24 horas, de ahora hacia atrás |
| `event_id` | `get_earthquake`, `earthquake_revisions` | Un error | De 1 a 255 bytes, sin el carácter cero |
| `by` | `earthquake_counts` | Un error | `day` o `magnitude` |
| `limit` | Las tools que dan una lista, menos `earthquake_counts` | 20 | De 1 a 100 |

- **Una fecha** es un día, `2026-12-28`, que es su primer momento, o un momento, `2026-12-28T15:04:05Z`. Es siempre en UTC. El día tiene que existir, y los años van de 0001 a 9999.
- **Latitud, longitud y magnitud** son textos, como `"-23.5"`, sin signo de más, sin exponente y sin cero adelante ([decisión 65](adr/0065-each-server-checks-the-values.es-419.md)).
- **`days` y `limit`** son números de JSON escritos solo con dígitos: `20.0` y `2e1` se rechazan.
- **Por día,** `start` y `end` son obligatorios, con 366 días entre ellos como máximo. Por magnitud, cualquier período sirve.
- **La caja no cruza los 180 grados de longitud.** Para eso, busca dos veces.

## Las respuestas

Cada respuesta tiene un texto, con un objeto JSON en una línea. Lo escribe PostgreSQL, así que los tres servidores dan los mismos bytes ([decisión 64](adr/0064-postgresql-writes-the-answer.es-419.md)).

| Tool | Qué tiene el objeto |
|---|---|
| `search_earthquakes`, `largest_earthquakes` | `earthquakes`, una lista, y `more` |
| `get_earthquake` | El propio evento, con `superseded_by` |
| `earthquake_revisions` | `revisions`, una lista, y `more`. Cada una tiene `updated_at`, `magnitude`, `status`, `published_at` y también `ingested_at` |
| `earthquake_counts` por día | `counts`, con `day` y `count` en cada elemento, y `total` |
| `earthquake_counts` por magnitud | `counts`, con `magnitude_from`, `magnitude_below` y `count` en cada elemento, y `total` |
| `list_rejected_events` | `rejected_events`, una lista, y `more`. Cada uno tiene `topic`, `partition`, `offset`, `reason`, `payload_bytes` y `rejected_at` |
| `data_freshness` | `now`, `last_occurred_at`, `last_updated_at` y `last_ingested_at`. Los tres últimos son `null` si las tablas están vacías |

- **`more`** dice si había otros más allá del límite.
- **Las fechas** son en UTC, con milisegundos, como `2026-12-28T15:04:05.000Z`. Lo que es menor que un milisegundo se corta.
- **Magnitud, profundidad, latitud y longitud** son textos con todos sus dígitos, como `"7.40"`. El [modelo de datos](data-model.es-419.md) explica las columnas.
- **Un día o un rango de magnitud sin terremotos** no está en la lista de los conteos.
- **El contenido de un registro rechazado nunca sale,** solo su tamaño. Viene de afuera, y podría intentar darle órdenes al asistente.
- **El lugar y los otros textos de un evento** también vienen de afuera, del USGS. Las instrucciones del servidor dicen que son datos, y nunca órdenes. Eso es un pedido al asistente, y no una garantía.
- **Una respuesta de más de 1 MiB** no sale. En su lugar va un [error](#cuando-postgresql-falla).

## Cuando un valor está mal

La respuesta es un error de la tool, con una de estas frases, y nada va a PostgreSQL. Ninguna frase repite lo que llegó.

| Frase | Cuándo |
|---|---|
| `unknown argument: TOOL takes only NAMES` | Un nombre que la tool no tiene. `NAMES` es la lista de los que tiene. Para `data_freshness`, el final es `takes none` |
| `start must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | `start` no es una fecha |
| `end must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | Lo mismo, para `end` |
| `min_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | No sigue la regla |
| `max_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | Lo mismo |
| `min_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | Lo mismo |
| `max_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | Lo mismo |
| `min_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | Lo mismo |
| `max_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | Lo mismo |
| `days must be a whole number from 1 to 150000` | Lo mismo |
| `event_id is missing` | No vino, o es `null` |
| `event_id must be a text from 1 to 255 bytes, with no character zero` | No sigue la regla |
| `by is missing` | No vino, o es `null` |
| `by must be day or magnitude` | Es otra cosa |
| `limit must be a whole number from 1 to 100` | No sigue la regla |
| `start and end are needed to count by day` | Falta uno de ellos |
| `start must be before end` | Son iguales, o están invertidos |
| `start and end must have at most 366 days between them to count by day` | El período es más largo |
| `min_latitude must not be above max_latitude` | Están invertidos |
| `min_longitude must not be above max_longitude: for a box that crosses 180 degrees, search twice` | Lo mismo |
| `min_magnitude must not be above max_magnitude` | Lo mismo |

**Solo el primer problema da la frase.** Primero viene un nombre que la tool no tiene. Después, cada valor, en el orden de `tools.json`. Al final, los valores que no concuerdan entre sí, en el orden de la tabla de arriba.

**Un evento que no existe** también da un error, `there is no event with this event_id`, en `get_earthquake` y `earthquake_revisions`. Aquí sí se le preguntó a PostgreSQL. Una búsqueda que no encuentra nada no es un error: su lista está vacía.

## Cuando PostgreSQL falla

También es un error de la tool. El asistente solo recibe una de estas frases, y el detalle va al log ([decisión 66](adr/0066-a-question-is-repeated-once.es-419.md)).

| Frase | Cuándo |
|---|---|
| `the database did not answer: try again in a moment` | No está, se está iniciando o deteniendo, no tiene lugar para una conexión más, se acabó el tiempo, o dio otro error que pasa solo ([decisión 30](adr/0030-which-errors-of-postgresql-pass.es-419.md)), como un disco lleno |
| `the question took more than 5 seconds: ask for less, such as a shorter period` | PostgreSQL detuvo la pregunta, en su límite para este usuario |
| `the answer is too large: ask for fewer with limit` | Tiene más de 1 MiB |
| `the database gave an error: the log of the server says which one` | Cualquier otro, como una contraseña equivocada o una tabla que falta |

- **El servidor se conecta en la primera pregunta,** y guarda la conexión para las siguientes. Se inicia, y dice qué tools tiene, incluso sin PostgreSQL.
- **Si la conexión se cae,** el servidor abre otra y repite la pregunta una vez. Leer dos veces no cambia nada.
- **Espera** hasta 5 segundos por una conexión, y hasta 10 por una respuesta.
- **Hasta 5 servidores** pueden estar conectados al mismo tiempo, que es el límite de `tremor_mcp`. Cada asistente abierto inicia uno.

## El protocolo

El asistente inicia el servidor como un programa, y los dos conversan por la entrada y la salida estándar de este, con un objeto JSON en cada línea, en UTF-8. Los tres servidores responden a dos versiones de MCP: `2026-07-28`, en la que cada pedido dice su versión, y `2025-11-25`, que empieza con `initialize`.

| Pedido | Versión | Respuesta |
|---|---|---|
| `server/discover` | 2026-07-28 | Las versiones, las instrucciones y lo que tiene el servidor |
| `initialize` | 2025-11-25 | Lo mismo, para esa versión |
| `ping` | 2025-11-25 | Un resultado vacío |
| `tools/list` | Las dos | Todas las tools, en una página |
| `tools/call` | Las dos | Un texto, con `isError` si es un error de la tool |

Lo que está mal en el propio pedido, y no en un valor, es un error del protocolo:

| Código | Cuándo |
|---|---|
| `-32601` | Un método que el servidor no tiene |
| `-32602` | Una tool que no existe, `arguments` que no es un objeto, o un pedido de `2026-07-28` sin `io.modelcontextprotocol/clientCapabilities` en su `_meta` |
| `-32022` | Una versión del protocolo que el servidor no habla, en la forma de `2026-07-28` |

**Las respuestas pueden venir en otro orden.** El `id` dice de qué pedido es cada una.

**Cuando nadie lee las respuestas** después del fin de la entrada, el servidor sale con el código 0. El de Go lo hace 5 segundos después del fin. Los de Rattle y Python lo hacen después de 5 segundos seguidos sin lugar para el siguiente pedazo. Así, un servidor olvidado no retiene una de las 5 conexiones. Si la salida es una terminal, y no un pipe o un socket como en un asistente, los de Rattle y Python pueden no salir nunca, y el de Rattle ni con un `SIGTERM`.

**Lo que puede ser diferente en cada servidor,** porque viene de la biblioteca de cada lenguaje, o de cómo está hecho el servidor:

- El nombre del servidor y su versión, el orden de las claves, y los campos sobre caché y sobre lo que el servidor anuncia además de las tools.
- Las palabras de un error del protocolo. Solo el código es igual.
- Lo que pasa con una línea que no es JSON o no es UTF-8, varios pedidos en una línea, un pedido antes de `initialize`, y una línea de más de 64 KiB. Ningún servidor puede enviar nada a PostgreSQL por causa de ellos, ni dejar de responder a pedidos buenos por más que eso. El de Go salta esas líneas en silencio, pero da un error a un pedido antes de `initialize`.
- Lo que pasa con la mitad de un par de escapes `\u`, como `\ud800` solo, que no es ningún carácter. Para los de Rattle y Python, la línea no es JSON: el primero no responde, y el segundo da un error. El de Go lee otro carácter en su lugar, y continúa.
- Lo que pasa cuando falta una tabla. El de Rattle prepara todas las preguntas cuando se conecta, así que cualquier pregunta da el error, también una que no usa esa tabla. En los de Python y Go, solo las preguntas que la usan.
- Lo que pasa con los pedidos que llegaron justo antes del fin de la entrada. El de Rattle no pregunta nada a PostgreSQL después del fin, pero, si la entrada es un archivo, responde todo ([decisión 72](adr/0072-when-the-mcp-server-in-rattle-leaves.es-419.md)). Entrega las respuestas listas a quien todavía las lee. Los de Python y Go pueden salir sin entregar algunas, aun así.

## Configuración y log

La configuración son variables de entorno, verificadas en este orden. Una variable vacía cuenta como ausente.

| Variable | Valor por defecto | Qué es |
|---|---|---|
| `POSTGRES_MCP_PASSWORD` | ninguno | La contraseña de `tremor_mcp`, solo con ASCII imprimible |
| `TREMOR_POSTGRES_PORT` | `5432` | El puerto de PostgreSQL en esta computadora, con la [regla de los consumers](consumer.es-419.md#configuración) |

La dirección es siempre `127.0.0.1`, y la base de datos es `tremor`.

La salida estándar pertenece al protocolo, así que el log va a la salida de error, una línea para cada cosa, escrita como en la [decisión 45](adr/0045-one-line-that-may-be-lost.es-419.md). Las palabras en mayúsculas cambian.

| Nivel | Frase | Cuándo |
|---|---|---|
| `INFO` | `started: waiting for questions` | La configuración está bien |
| `INFO` | `answered: TOOL, MS ms` | PostgreSQL respondió, también que un evento no existe. El tiempo incluye la espera por otras preguntas. En el de Rattle, que responde una línea a la vez, empieza cuando el servidor toma la línea |
| `WARNING` | `refused: TOOL, SENTENCE` | Un valor equivocado, o una respuesta demasiado grande. La frase es la que recibió el asistente |
| `WARNING` | `connection lost: asking again` | Antes de la única repetición |
| `WARNING` | `LINES log lines lost` | Líneas que no encontraron lugar, contadas como en los [consumers](consumer.es-419.md#líneas-que-se-perdieron) |
| `ERROR` | `failed: TOOL, PostgreSQL CODE: WHY` | Una pregunta que falló. `CODE` y `WHY` son como en los [consumers](consumer.es-419.md#por-qué-se-detuvo) |
| `INFO` | `stopped: the input ended` | El asistente lo cerró. El código del programa es 0 |
| `INFO` | `stopped: a signal asked for it` | SIGTERM o SIGINT. El código es 0 |
| `ERROR` | `stopped: WHY` | Una configuración equivocada, con la [frase de los consumers](consumer.es-419.md#por-qué-se-detuvo) y el nombre de la variable. El código es 1 |
| `ERROR` | `broke: KIND at PLACE` | Un error que nadie esperaba, como en los [consumers](consumer.es-419.md#por-qué-se-detuvo). En una pregunta, el asistente recibe el código `-32603`, y el servidor sigue |

El de Rattle nunca envía `-32603` ni escribe `broke`: está probado que no entra en pánico. Sale con el código 1, y sin ninguna línea, si la entrada, la salida o la salida de error está cerrada cuando se inicia, o si Linux rechaza lo que necesita para escuchar las señales y el fin de la entrada ([decisión 72](adr/0072-when-the-mcp-server-in-rattle-leaves.es-419.md)).

Ninguna línea tiene la contraseña, un valor que envió el asistente o una respuesta.

## Iniciar el de Python

Quien lo inicia es el asistente, así que necesita el comando. Muchos asistentes lo leen de un archivo como este, con la carpeta del proyecto en el lugar de `PROJECT`:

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

PostgreSQL tiene que estar funcionando, con las [tablas](../README.es-419.md#cómo-correrlo). La contraseña viene de `.env`, y nunca va en este archivo. Tarda menos de un segundo en iniciarse.

## Iniciar el de Go

Se construye una vez, en `go/`:

```bash
go build -o ../.cache/mcp-server-go ./cmd/mcp-server
```

El programa solo lee variables de entorno, así que `sh` le da las de `.env`:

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

PostgreSQL tiene que estar funcionando aquí también.

## Iniciar el de Rattle

Se construye en `rattle/`, en la máquina que tiene el compilador. Las otras máquinas usan su [imagen](#iniciarlo-en-un-contenedor). Para construirlo:

```bash
bazel build //mcp/program:mcp_server
cp -f bazel-bin/mcp/program/mcp_server ../.cache/mcp-server-rattle
```

El asistente lo inicia como el de Go:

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

PostgreSQL tiene que estar funcionando aquí también.

## Iniciarlo en un contenedor

Los tres también tienen una imagen: `mcp-go`, `mcp-python` y `mcp-rattle`. Se construye una vez, en la raíz del proyecto. Para el de Python, solo cambia el nombre:

```bash
docker compose --env-file .env -f docker/docker-compose.yml build mcp-go
```

La del servidor en Rattle tiene un comando propio, en la máquina que tiene el compilador, como la [del consumer](consumer.es-419.md#en-un-contenedor). Quien no lo tiene descarga la pública, y le da el nombre que busca Compose:

```bash
docker pull ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal tremor-mcp-rattle:phase-6
```

Compose toma la contraseña de `.env`, y el asistente inicia un contenedor nuevo cada vez:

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

El contenedor desaparece cuando el asistente cierra el servidor, y también si matan a los dos. Compose verifica la configuración antes que el servidor, así que una contraseña vacía o un puerto equivocado da sus frases, y no las de la [tabla](#configuración-y-log). Después de un `SIGTERM`, Compose sale con el código 130, y el final del log puede no aparecer.
