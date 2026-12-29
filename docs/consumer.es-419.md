# El consumer: configuración y log

[English](consumer.md) · [Português (Brasil)](consumer.pt-BR.md) · **Español (Latinoamérica)**

Los tres consumers, en Rattle, Python y Go, leen la misma configuración y escriben las mismas frases en el log. Esta página es el contrato entre ellos.

## Configuración

Son variables de entorno. Están en `.env.example`. Una variable vacía cuenta como ausente. Se verifican en el orden de la tabla, y la primera incorrecta detiene al consumer, con una de [estas frases](#por-qué-se-detuvo). `testdata/settings-v1.json` tiene valores buenos e incorrectos de cada una, y las pruebas de los consumers los prueban todos.

El producer y `show-messages` también usan el tópico y el puerto de Kafka, y verifican los dos con las mismas reglas, orden y frases, antes de leer un feed o de conectarse. Con uno de ellos incorrecto, `produce` sale con código 0, como los consumers ([decisión 44](adr/0044-when-docker-starts-it-again.es-419.md)). `produce --once` y `show-messages`, que ejecuta una persona o un script, salen con código 1.

| Variable | Valor inicial | Qué es |
|---|---|---|
| `POSTGRES_CONSUMER_PASSWORD` | ninguno | La contraseña del usuario `tremor_consumer`. Sin ella, el consumer se detiene antes de conectarse. Solo ASCII imprimible ([decisión 3](adr/0003-scram-written-in-rattle.es-419.md)). |
| `TREMOR_TOPIC` | `earthquakes` | El tópico: de 1 a 249 letras sin acento, dígitos, `.`, `_` o `-`, pero no solo `.` o `..`. Solo cambia cuando el log es otro ([decisión 41](adr/0041-the-consumer-recognizes-the-log.es-419.md)). |
| `TREMOR_KAFKA_PORT` | `9092` | El puerto de Kafka en esta computadora: de 1 a 5 dígitos, y de 1 a 65535. |
| `TREMOR_POSTGRES_PORT` | `5432` | El puerto de PostgreSQL en esta computadora, con la misma regla. |

La dirección es siempre `127.0.0.1`, la base de datos es `tremor` y la partición es la 0. Ninguna variable del propio PostgreSQL, como `PGHOSTADDR`, cambia la conexión. Para iniciar el de Python, en `python/`: `uv run --env-file ../.env consume`. El de Go, en `go/`: `(set -a; . ../.env; go run ./cmd/consume)`. El de Rattle, en `rattle/`, en la computadora que tiene el compilador: `bazel build //consumer/program:consume`, y luego `(set -a; . ../.env; bazel-bin/consumer/program/consume)`. Solo un consumer se ejecuta a la vez.

### En un contenedor

Los tres también tienen una imagen: `consume-go`, `consume-python` y `consume-rattle`. En la raíz del proyecto, con Kafka y PostgreSQL en ejecución y el `.env` listo, estos comandos construyen e inician el de Go, muestran su log y lo detienen. Para el de Python, solo cambia el nombre:

```bash
docker compose --env-file .env -f docker/docker-compose.yml up --detach --build consume-go
docker compose --env-file .env -f docker/docker-compose.yml logs --follow consume-go
docker compose --env-file .env -f docker/docker-compose.yml stop consume-go
```

La imagen del de Rattle tiene un comando propio, porque el programa viene del compilador, y no de Docker. Solo funciona en la computadora que tiene el compilador, sin cambios fuera de Git y con el programa ya hecho. El log y la parada son como arriba, con `consume-rattle`:

```bash
scripts/build_rattle_image.sh consume-rattle
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

Sus etiquetas dicen de dónde viene el programa: el commit de este proyecto y el de Rattle, el SHA-256 del compilador y el del programa, y el pull request con la salida de las pruebas. El CI no construye esta imagen. Prueba la pública, y falla si lo que usa de `rattle/` no es igual al del commit de su etiqueta.

Las tres también son públicas, en los [paquetes del proyecto](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), para x86-64, y el [diario](journal/phase-6.es-419.md#las-seis-imágenes-son-públicas) tiene los digests de las de hoy. Así, la de Rattle también corre en una computadora sin el compilador. El segundo comando le da el nombre que busca Compose:

```bash
docker pull ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal tremor-consumer-rattle:phase-6
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

Ninguno de ellos se inicia junto con los demás: cada uno solo por su nombre. Docker lo inicia de nuevo si muere o se rompe, y lo deja en paz después de `stop`, o si se detiene por su cuenta, como en la [decisión 44](adr/0044-when-docker-starts-it-again.es-419.md). `docker run --env-file` no hace lo mismo: mantiene las comillas del `.env` como parte de la contraseña, y Compose las quita.

## Frases del log

La [decisión 45](adr/0045-one-line-that-may-be-lost.es-419.md) dice cómo se escribe una línea. Estos son los textos, después del nivel. Las palabras en mayúsculas cambian.

| Nivel | Frase | Cuándo |
|---|---|---|
| `INFO` | `started: topic TOPIC, from the start` | Nunca se guardó nada de este tópico. |
| `INFO` | `started: topic TOPIC, from offset OFFSET` | Sigue desde donde se detuvo. |
| `INFO` | `batch saved: RECORDS records, next offset OFFSET, MS ms` | Una línea para cada parte, cuando toda ella está guardada. Una parte tiene hasta 1.000 `records`, y normalmente es una transacción ([decisión 40](adr/0040-a-large-response-is-saved-in-parts.es-419.md)). En `RECORDS` cuentan los guardados y los rechazados. |
| `INFO` | `stopped: a signal asked for it` | SIGTERM o SIGINT. |
| `WARNING` | `refused: offset OFFSET, REASON` | Una línea para cada record rechazado, antes de la línea de su parte. `REASON` es uno de los motivos de la [lista](message-format.es-419.md#lo-que-rechaza-un-consumer-y-en-qué-orden). |
| `WARNING` | `trying again in SECONDS s: WHY` | PostgreSQL no aceptó una parte, o no está cuando el consumer inicia, y eso puede pasar. Después de una señal no hay línea, porque no hay otro intento. Si se pierde la respuesta a un `COMMIT`, el de Rattle intenta otra vez de inmediato, sin línea, y solo escribe esto y espera la segunda vez seguida. Los de Python y Go lo hacen ya la primera vez. Si solo un rechazo, o la fila del offset, ya estaba ahí, es al revés: el de Python escribe esto y espera, y los otros intentan de nuevo de inmediato ([decisión 61](adr/0061-what-the-program-carries-to-the-next-part.es-419.md)). |
| `WARNING` | `Kafka: WHY` | Un problema con Kafka que pasa. El cliente se conecta otra vez solo. Cada tipo de error sale una vez en una caída, y de nuevo cada 30 segundos mientras dura. Para el de Rattle, una caída termina con cualquier lectura buena, incluso vacía. Para los de Python y Go, termina cuando llega algo nuevo del tópico: una segunda caída antes de eso es la misma. |
| `WARNING` | `LINES log lines lost` | Líneas que no encontraron espacio, como se explica abajo. |
| `ERROR` | `stopped: WHY` | Se detuvo del todo, y alguien tiene que mirar. |

`MS` es el tiempo del último intento, en milisegundos enteros, redondeado hacia abajo: desde su comienzo, con la conexión nueva si hizo falta, hasta la respuesta a `COMMIT`. Si el intento solo descubrió que la parte ya estaba guardada, termina cuando eso se sabe.

**Una parte que ya estaba guardada hasta la mitad** ([decisión 42](adr/0042-after-not-known-read-the-offset.es-419.md)) solo tiene sus líneas cuando el resto también está guardado: una por cada record rechazado, y un solo `batch saved`, que los cuenta a todos.

## Por qué se detuvo

Lo que viene después de `stopped: `, como error. El código del programa es 0 en todos ([decisión 44](adr/0044-when-docker-starts-it-again.es-419.md)).

| Frase | Cuándo |
|---|---|
| `POSTGRES_CONSUMER_PASSWORD is missing or empty` | No hay contraseña. |
| `POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII` | Cualquier carácter que no está entre el espacio y `~`. |
| `TREMOR_TOPIC is not a name of a topic` | No sigue la [regla](#configuración). |
| `TREMOR_KAFKA_PORT is not a port` | Lo mismo. |
| `TREMOR_POSTGRES_PORT is not a port` | Lo mismo. |
| `offset OFFSET: version VERSION is unknown` | Un mensaje de otra versión. Todo lo anterior está guardado. |
| `the record at offset OFFSET is not the one that was saved: the topic was made again, or lost its end` | Otro log ([decisión 41](adr/0041-the-consumer-recognizes-the-log.es-419.md)). |
| `offset OFFSET is not in the log, WHY` | El log es más corto que lo guardado, o su comienzo ya no está. Si todavía no llegó ningún record, el de Python escribe `of the start` en lugar del número. |
| `there is no partition 0 of a topic TOPIC` | Durante 60 segundos. |
| `a refused record from OFFSET to OFFSET is already there, and the offset is not: is it another log with the same name?` | También otro log ([decisión 47](adr/0047-a-row-that-is-already-there.es-419.md)). Los dos son el primer y el último record de la parte. Si la parte ya estaba guardada hasta la mitad, el de Rattle empieza en el primer record que falta. |
| `the offset is OFFSET, and not from OFFSET to OFFSET: somebody else moves it` | Dos consumers al mismo tiempo. El primer `OFFSET` es el de la base de datos, o `missing` si la fila ya no está. El segundo es el que estaba guardado antes de la parte, o el de su primer record si no había nada. El tercero es el que sigue a su último record. Si la parte ya estaba guardada hasta la mitad, el segundo es donde se detuvo, pero en el de Go sigue siendo el de antes de la parte. |
| `Kafka: WHY` | Kafka o su cliente dio un error que no pasa. |
| `PostgreSQL CODE: WHY` | PostgreSQL dio un error que no pasa. `CODE` tiene 5 caracteres, o es `connection` si no hay código. |

Donde hay `WHY`, cada consumer tiene las palabras de su propio cliente. Ninguna frase tiene una contraseña, ni nada de un mensaje, y la de una variable incorrecta nunca tiene su valor. De un error de PostgreSQL, los de Python y Go solo escriben el mensaje principal: el detalle tiene la fila entera.

El de Rattle no escribe nada de ese mensaje, porque también puede tener valores. Su `WHY` tiene palabras propias, según el código: `the password is wrong` (`28P01`), `it was told to stop` (`57P01`), `it is starting or stopping` (`57P03`), `a table is missing` (`42P01`) y `the user may not do this` (`42501`). Para cualquier otro, dice `it gave this error`. Si el código no tiene 5 letras mayúsculas o dígitos, `connection` va en su lugar.

Dos frases más, también como error, son para lo que un nuevo inicio puede resolver. El programa sale con el código 1, y Docker lo inicia otra vez:

| Frase | Programa | Cuándo |
|---|---|---|
| `broke: KIND at PLACE` | Python y Go | Un error que nadie esperaba. Solo tiene el tipo y el lugar, y nada del propio error. |
| `broke: records are waiting from offset OFFSET, and the client of Kafka does not bring them` | Solo Go | Dos veces seguidas, con 30 segundos entre ellas, Kafka dijo que hay `records`, y ninguno llegó ([decisión 53](adr/0053-how-go-reads-kafka.es-419.md)). |

El de Rattle no tiene una frase para esto. Sale con el código 1, y sin ninguna línea, si la salida de errores está cerrada o si no puede escuchar las señales ([decisión 61](adr/0061-what-the-program-carries-to-the-next-part.es-419.md)).

## Líneas que se perdieron

Esto completa la [decisión 45](adr/0045-one-line-that-may-be-lost.es-419.md), para los tres consumers. Ella dice que el número de líneas perdidas va en la próxima línea que salga. Va en una línea propia, ya que el final de un texto largo se corta en 512 bytes:

- Antes de la próxima línea, el consumer escribe `LINES log lines lost`, como en `3 log lines lost`.
- El conteo solo vuelve a 0 si esa línea sale.
- Si no sale, la próxima línea no se intenta y suma uno al conteo. La propia línea del conteo nunca cuenta.
