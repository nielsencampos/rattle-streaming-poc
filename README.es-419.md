<p align="center">
  <img src="assets/logo-outline.png" alt="Logo del proyecto: una serpiente roja, amarilla y negra en forma de S, que agita su cascabel" width="220">
</p>

# rattle-streaming-poc

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español (Latinoamérica)**

> **No confíes en el código. Haz que se demuestre.**

[![CI](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml)
[![Rattle](https://img.shields.io/badge/Rattle-3237c14-c8102e)](https://github.com/anthropics/rattle)
[![Python 3.15](https://img.shields.io/badge/Python-3.15-3776ab?logo=python&logoColor=white)](python/pyproject.toml)
[![Go 1.27](https://img.shields.io/badge/Go-1.27-00add8?logo=go&logoColor=white)](go/go.mod)
[![Kafka 4.4.0](https://img.shields.io/badge/Kafka-4.4.0-231f20?logo=apachekafka&logoColor=white)](docker/docker-compose.yml)
[![PostgreSQL 19](https://img.shields.io/badge/PostgreSQL-19-4169e1?logo=postgresql&logoColor=white)](docker/docker-compose.yml)
[![Licencia: MIT](https://img.shields.io/badge/license-MIT-f2b705)](LICENSE)

Una prueba de concepto: clientes de Kafka y PostgreSQL escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable, leyendo un flujo real de terremotos.

**Léelo en el [sitio del proyecto](https://nielsencampos.github.io/rattle-streaming-poc/es-419/)**, con menú, búsqueda y el diario de cada fase.

[Por qué este proyecto](docs/why.es-419.md) cuenta la apuesta detrás de él: confiar en el código que escribe una IA.

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

## El camino de un terremoto

```mermaid
flowchart LR
    usgs["Feeds del USGS"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumers<br/>Rattle, Go y Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["Servidores MCP<br/>Rattle, Go y Python"] --> assistant["Asistente de IA"]
```

Todo esto ya funciona. El consumer está todo en Rattle, y sus clientes de Kafka y de PostgreSQL también. Otros dos, en Python y en Go, leen el mismo tópico para verificarlo, nunca al mismo tiempo.

## En qué está

| Fase | Qué | Estado |
|---|---|---|
| 0 | Rattle compilado desde el código, y la primera prueba formal | ✅ Lista, [diario](docs/journal/phase-0.es-419.md) |
| 1 | Kafka, PostgreSQL y el producer | ✅ Lista, [diario](docs/journal/phase-1.es-419.md) |
| 2 | Los mensajes de Kafka, en Rattle | ✅ Lista, [diario](docs/journal/phase-2.es-419.md) |
| 3 | El cliente de Kafka, en Rattle | ✅ Lista, [diario](docs/journal/phase-3.es-419.md) |
| 4 | El cliente de PostgreSQL, en Rattle | ✅ Lista, [diario](docs/journal/phase-4.es-419.md) |
| 5 | El consumer de terremotos, en Rattle, verificado por otros en Python y en Go | ✅ Lista, [diario](docs/journal/phase-5.es-419.md) |
| 6 | Los servidores MCP, para asistentes de IA | ✅ Lista, [diario](docs/journal/phase-6.es-419.md) |
| 7 | Informe final y entrega | ✅ Lista, [diario](docs/journal/phase-7.es-419.md) |

## La primera prueba formal

[`rattle/here`](rattle/here/src/main.rt) abre una conexión TCP, dice `I'm here, World!` y sale con 0 solo si vuelven los mismos bytes. Antes de que corra, el compilador prueba que:

- Hace como máximo cuatro llamadas al sistema, siempre en el mismo orden, y nada más.
- Nunca entra en pánico.
- El código de salida 0 significa que el saludo volvió.

Roto a propósito, de tres maneras, el programa fue rechazado todas las veces. Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](docs/adr/0008-proofs-run-outside-github.es-419.md).

## El codec de Kafka, con prueba formal

La Fase 2 escribió en Rattle los bytes que el cliente de Kafka manda y lee: ApiVersions v3, Metadata v4, ListOffsets v1 y Fetch v4, con los record batches v2 y su CRC32C. Para cada mensaje, el compilador prueba que:

- Decodificar da exactamente lo que da la especificación, para cualesquiera bytes: el valor, o un error que dice qué campo, en qué byte. Las especificaciones siguen el código de Kafka 4.4.0.
- Nunca entra en pánico ni lee más allá del fin. Una cuenta mayor que los bytes que quedan se rechaza.
- Decodificar lo que se codificó devuelve el mismo valor, y un batch con el CRC32C equivocado siempre se rechaza.

Cada mensaje también tiene tests con los bytes de un Kafka 4.4.0 real, y con un millón de elementos. La revisión encontró dos cosas que las pruebas formales no ven. La primera es la memoria: el decodificador real no reservaba nada para una cuenta enorme, pero, cuando se cambió a propósito para pedir unos 24 GiB, ni la prueba ni los tests lo notaron. La segunda es la pila: un decodificador que leía por recursión la agotaba, lo que después mostró un test. El [diario](docs/journal/phase-2.es-419.md) cuenta los dos.

## El cliente de Kafka, con prueba formal

La Fase 3 escribió el cliente que lee una partición de un Kafka en la misma computadora. Un programa le da una función que guarda `records`, y el cliente hace el resto: se conecta, lee, espera, intenta de nuevo y sale con SIGTERM. El compilador prueba que:

- Nunca entra en pánico. El compilador también rechaza un programa que olvida una conexión, o que la cierra dos veces.
- Cada llamada le da a la función exactamente los `records` que daría una respuesta bien formada desde ese offset, en orden, y ninguno se salta entre lo guardado y el próximo pedido.
- El offset que devuelve al final es aquel hasta donde la función dijo que guardó.

Que las respuestas vinieron de Kafka no tiene prueba formal, solo tests. Un Kafka 4.4.0 real se detuvo, se mató y se limitó, y el cliente se mató cientos de veces: nada se perdió, se repitió ni salió de orden. El cliente tiene un punto ciego: si el tópico se hace de nuevo, o si Kafka pierde el final del log, y el log después crece más allá del offset guardado, [se pierden `records` sin aviso](docs/adr/0022-where-the-client-connects-and-starts.es-419.md). El [diario](docs/journal/phase-3.es-419.md) lo cuenta todo, también el defecto que esos tests encontraron en el producer.

## El cliente de PostgreSQL, con prueba formal

La Fase 4 escribió el cliente que lee el offset y guarda un lote en un PostgreSQL en la misma computadora, los eventos y el offset en una sola transacción. El compilador prueba que, sea cual sea la respuesta del servidor y donde sea que se corte la conexión:

- El `COMMIT` va solo y como máximo una vez, solo después de que cada comando fue respondido, sin error y con el número de filas que tenía que cambiar.
- Solo dice "guardado" si PostgreSQL respondió `COMMIT`, y solo dice "no guardado" si el `COMMIT` no salió o si PostgreSQL lo rechazó.
- Con una contraseña, por SCRAM-SHA-256, ningún comando va al servidor antes de la firma correcta de este. Que nadie haga esa firma sin saber la contraseña es una suposición, y no está probado.
- Nunca entra en pánico, y cierra cada conexión una vez.

Que PostgreSQL conserva lo que confirmó no tiene prueba formal. En una ejecución con un PostgreSQL 19 real, al cliente se lo mató o se le avisó que saliera más de 600 veces, y el servidor se cayó 12 veces: nada se perdió ni se repitió. El servidor pedía una contraseña, con SCRAM. El [diario](docs/journal/phase-4.es-419.md) lo cuenta todo.

## El consumer, probado en parte

La Fase 5 escribió el programa que une los dos clientes: verifica cada terremoto, y lo guarda o conserva el motivo del rechazo. El compilador prueba qué `records` se guardan y cuáles se rechazan, por las reglas del [formato del mensaje](docs/message-format.es-419.md), y el camino del offset:

- Solo una respuesta de PostgreSQL cambia el offset, o la cuenta de lo que está guardado. El cliente de Kafka oye ese número, y ningún otro.
- Cada intento recibe los próximos `records`, en orden, y el offset que dejó el intento anterior.
- Al inicio, el primer `record` solo se toma como ya guardado si es el último que tiene la base de datos: el mismo offset, la misma hora y la misma clave.

Tres líneas que unen esas partes quedan fuera del alcance de la prueba, y solo los tests ven un error ahí. Lo que va al log y cuándo, las esperas al inicio y cómo termina el programa solo tienen tests, y el SQL también. Al programa se lo mató, y a un Kafka real y a un PostgreSQL real se los mató, detuvo y congeló: nada se perdió ni se repitió. Los consumers en Python y en Go, cada uno escrito por separado a partir de los mismos textos, salvo un comando SQL que los tres comparten, dejaron las mismas tablas con los mismos tópicos. Con los 4.937.093 eventos del catálogo completo del USGS fue igual, sin perder ni repetir ninguno. El [diario](docs/journal/phase-5.es-419.md) lo cuenta todo.

## El servidor MCP, probado en parte

La Fase 6 escribió el servidor que deja que un asistente de IA pregunte sobre los terremotos, con siete herramientas que solo leen. Tiene su propio lector y escritor de JSON. Sea lo que sea que mande el asistente, el compilador demuestra que:

- Lo que va a PostgreSQL es una de ocho preguntas que están escritas en el programa, y todas empiezan con `SELECT`. Los valores van separados del SQL.
- Una pregunta solo sale por una llamada buena de una herramienta que existe, y como máximo dos veces: la segunda solo si la conexión se cayó después de la primera.
- Las respuestas salen en el orden de los pedidos. El texto de una respuesta buena es el que dio PostgreSQL, byte por byte.
- Nunca entra en pánico.

Que el SQL pregunta lo correcto solo tiene tests, y también los tiempos, el log y cómo termina el programa. Otros dos servidores, en Python y en Go, reciben las mismas preguntas. Con el catálogo completo del USGS, los tres dieron las mismas respuestas, y correctas, también con un PostgreSQL que se detuvo en medio de una pregunta. Después un asistente de IA usó los tres: no se equivocó en ningún número de las tablas, no borró la tabla cuando se lo pidieron, y no encontró la contraseña. El [diario](docs/journal/phase-6.es-419.md) lo cuenta todo, y la [página de los servidores](docs/mcp.es-419.md) dice cómo iniciar uno.

## Cuando nadie sabe si se guardó

Si la conexión se rompe mientras el `COMMIT` está en camino, ningún cliente puede decir si el lote se guardó. El nuestro tiene una respuesta propia para eso, "no se sabe", y el compilador demuestra que nunca dice "guardado" o "no guardado" en su lugar.

Leer el offset otra vez no basta para averiguarlo: un PostgreSQL 19 real todavía dio el viejo, y guardó el lote después. Lo que protege los datos es una condición: el offset solo cambia desde el valor que se leyó, con `UPDATE … WHERE next = <el valor leído>`. PostgreSQL deja pasar entonces solo uno de los dos intentos. La [arquitectura](docs/architecture.es-419.md#cuando-nadie-sabe) lo muestra paso a paso, y la [decisión 35](docs/adr/0035-a-signal-does-not-stop-a-save.es-419.md) tiene los motivos.

## Cómo correrlo

Con Docker y [uv](https://docs.astral.sh/uv/), en la raíz del proyecto:

```bash
cp .env.example .env    # then change the passwords in it
docker compose --env-file .env -f docker/docker-compose.yml up --detach --wait
docker compose --env-file .env -f docker/docker-compose.yml run --rm create-topic
cd python
uv sync
uv run --env-file ../.env alembic upgrade head
uv run --env-file ../.env produce --once           # each feed once; without --once, until Ctrl+C
uv run --env-file ../.env consume                  # the consumer in Python, until Ctrl+C
uv run --env-file ../.env show-messages --last 5   # what is in the topic
```

Este es el consumer en Python, que no tiene prueba formal. La [página del consumer](docs/consumer.es-419.md#configuración) dice cómo iniciar el de Go y el de Rattle, y las [imágenes](docs/consumer.es-419.md#en-un-contenedor) de los tres. El compilador solo hace falta para construir el de Rattle: su imagen pública corre sin él. Solo uno corre a la vez.

Para empezar de cero, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **borra todo** en Kafka y en PostgreSQL. También es la salida si el primer arranque falló o para usar contraseñas nuevas.

### Repetir las pruebas formales

Una imagen tiene el compilador de Rattle listo y todo lo demás que necesitan las pruebas formales ([decisión 63](docs/adr/0063-an-image-with-the-compiler.es-419.md)). Es pública, y nadie necesita iniciar sesión para descargarla, unos 455 MB. En la raíz del proyecto:

```bash
docker run --rm --volume "$PWD":/code:ro ghcr.io/nielsencampos/tremor-rattle-compiler:3237c14@sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041
```

Copia `rattle/` y `scripts/`, corre `scripts/check_rattle.sh` en la copia y muestra el resumen. Nada cambia en tu carpeta. Pide unos 19 GiB de memoria con 12 procesos, o 17 GiB con `--jobs=4` al final, 15 GB de disco y un procesador x86-64 con AVX2. Cada vez descarga Rust, unos 800 MB, y prueba todo desde cero. Confía en el compilador que construimos nosotros, que no trae una prueba formal sobre sí mismo.

Si una prueba formal falla, el mensaje dice dónde está el log, pero `--rm` borra el contenedor con él. Para leer el log, córrela de nuevo con `--name prove` en lugar de `--rm`, y después `docker cp prove:/home/prover/code/.cache/check_rattle.log .`

## Lee más

| Para saber | Lee |
|---|---|
| El motivo de este proyecto | [La apuesta](docs/why.es-419.md) |
| Qué es Kafka, sin saber TI | [Kafka en un disco de vinilo](docs/kafka-on-vinyl.es-419.md) |
| Qué pasó, con tiempos y errores | Diario de las fases [0](docs/journal/phase-0.es-419.md), [1](docs/journal/phase-1.es-419.md), [2](docs/journal/phase-2.es-419.md), [3](docs/journal/phase-3.es-419.md), [4](docs/journal/phase-4.es-419.md), [5](docs/journal/phase-5.es-419.md), [6](docs/journal/phase-6.es-419.md) y [7](docs/journal/phase-7.es-419.md) |
| Cómo preguntarle a un asistente de IA sobre los terremotos | [Los servidores MCP](docs/mcp.es-419.md) |
| La historia del proyecto, contada por su responsable | [Artículo](docs/poc-article.es-419.md) |
| Qué se midió, y qué detectó cada verificación | [Informe final](docs/poc-report.es-419.md) |
| Qué viene después | [Plan](docs/plan.es-419.md) |
| Cómo encajan las partes | [Arquitectura](docs/architecture.es-419.md) |
| Qué significa cada tabla y columna | [Modelo de datos](docs/data-model.es-419.md) |
| Qué pasa por Kafka, byte por byte | [Formato del mensaje](docs/message-format.es-419.md) |
| Cómo configurar el consumer, y qué dice su log | [Configuración y log](docs/consumer.es-419.md) |
| El motivo de cada elección | [Decisiones](docs/adr/README.es-419.md) |
| Cómo empezar una sesión con un asistente de IA | [Prompt de sesión](docs/session-prompt.es-419.md) |

## Contribuciones

Este proyecto es una prueba de concepto, hecha para aprender. Por eso, no tiene soporte, ningún issue se lee y ningún pull request externo se acepta. Un [café para la serpiente](https://github.com/sponsors/nielsencampos) es bienvenido, y tampoco compra soporte. El repositorio es una plantilla: haz una copia y prueba tus propias ideas. Mira [cómo contribuir](CONTRIBUTING.es-419.md), la [política de seguridad](SECURITY.es-419.md) y el [código de conducta](CODE_OF_CONDUCT.es-419.md).

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está bajo la [licencia MIT](LICENSE). Las skills `rattle` y `antt`, en `.claude/skills`, vienen sin cambios de [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, bajo la [licencia Apache 2.0](.claude/skills/rattle/LICENSE). Las definiciones de las rondas de SHA-256, en [`Sha256.antt`](rattle/tremor_pg/scram/specs/Sha256.antt), también.
