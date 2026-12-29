# Arquitectura

[English](architecture.md) · [Português (Brasil)](architecture.pt-BR.md) · **Español (Latinoamérica)**

Cómo encajan las partes. Esta página crece con cada pull request y dice qué existe y qué es todavía un plan. Si Kafka es nuevo para ti, empieza por el [disco de vinilo](kafka-on-vinyl.es-419.md).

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

Kafka y PostgreSQL corren en Docker, solo en esta máquina: ningún puerto queda abierto a la red. `docker/docker-compose.yml` tiene las versiones exactas.

```mermaid
flowchart LR
    usgs["Feeds del USGS"]
    producer["Producer<br/>Python"]
    kafka[("Kafka 4.4.0<br/>tópico earthquakes")]
    consumer["Consumers<br/>Rattle, Python y Go"]
    postgres[("PostgreSQL 19.0<br/>base de datos tremor")]
    mcp["Servidores MCP<br/>Rattle, Python y Go"]
    migrations["Migrations<br/>Alembic"]

    usgs --> producer --> kafka --> consumer --> postgres
    migrations --> postgres
    postgres --> mcp
```

Solo un consumer corre a la vez. Kafka tiene un nodo, que es broker y controller, y ninguna contraseña. Nunca crea un tópico por sí solo: un comando crea `earthquakes`, con una partición, sin compresión y sin vencimiento.

## El producer

Un programa que hace una cosa a la vez: espera el próximo feed, lo lee, envía lo nuevo y aguarda a que Kafka confirme. Antes del primer feed, verifica su [configuración](consumer.es-419.md#configuración), con las reglas del consumer.

```mermaid
flowchart TD
    wait["Esperar el próximo feed"]
    ask["Pedir al USGS, solo si cambió"]
    read["Leer cada evento con Decimal"]
    bad["Registrar y contar el malformado"]
    known{"¿Ya se envió?"}
    send["Codificar y enviar a Kafka"]
    confirmed{"¿Confirmó el broker?"}
    remember["Guardar como enviado"]
    again["Pedir el feed completo la próxima vez"]

    wait --> ask
    ask -->|"304"| wait
    ask -->|"sin respuesta o error: esperar más"| wait
    ask -->|"200"| read
    read --> bad
    read --> known
    known -->|"sí"| wait
    known -->|"no"| send --> confirmed
    confirmed -->|"sí"| remember --> wait
    confirmed -->|"no"| again --> wait
```

Lo que se envió está solo en la memoria. Si Kafka no confirma en 30 segundos, el programa abandona ese producer y crea otro, porque la biblioteca puede no conectarse nunca más. Después de un reinicio, todo lo que está en los feeds va otra vez, y el consumer ignora lo que ya tiene. El [formato del mensaje](message-format.es-419.md) describe los bytes, y las decisiones [11](adr/0011-confluent-kafka-for-the-producer.es-419.md), [12](adr/0012-a-binary-message-of-our-own.es-419.md) y [13](adr/0013-two-feeds-the-day-and-the-week.es-419.md) dicen por qué es así.

## El cliente de Kafka

Una biblioteca en Rattle, que lee una partición del Kafka en 127.0.0.1. El programa que la usa le da una función que guarda `records` y otra que escucha lo que pasa, y nunca escribe el loop.

```mermaid
flowchart TD
    open["Se conecta, y pregunta las versiones,<br/>el líder y, la primera vez,<br/>el comienzo del log"]
    ask["Pide records desde un offset"]
    save["La función del programa los guarda"]
    wait["Cuenta lo que pasó, y espera:<br/>100 ms, hasta 5 s"]
    stop["Cierra, y devuelve<br/>el offset que está guardado"]

    open --> ask
    ask -->|"records, revisados"| save
    save -->|"guardados"| ask
    save -->|"intentar de nuevo, tras una espera"| save
    save -->|"parar"| stop
    open -->|"un error que pasa"| wait
    ask -->|"un error que pasa"| wait
    wait --> open
    ask -->|"un error que no pasa"| stop
```

SIGTERM termina cualquier espera al instante. Mientras la función trabaja, el cliente espera su respuesta. El offset solo avanza cuando la función dice que guardó, así que después de una caída vienen otra vez los mismos `records`, y la función tiene que guardar los `records` y el offset juntos. Es Kafka el que espera para juntar `records`, así que el cliente no guarda nada entre dos pedidos. Las decisiones [17](adr/0017-the-function-says-how-far-it-saved.es-419.md) a [27](adr/0027-records-of-aborted-transactions-come-too.es-419.md) tienen los motivos, y la [22](adr/0022-where-the-client-connects-and-starts.es-419.md) tiene su punto ciego.

## El cliente de PostgreSQL

Una biblioteca en Rattle, con una conexión al PostgreSQL en 127.0.0.1 y un lote a la vez. El programa le da todos los comandos cuando se abre, y cada `save` es una transacción.

```mermaid
flowchart TD
    open["Se conecta, entra y prepara<br/>los comandos y las preguntas"]
    read["Pregunta el offset"]
    send["BEGIN, y después los comandos<br/>en grupos de hasta 1.000"]
    commit["COMMIT, solo"]
    saved["Guardado"]
    undone["No guardado: cierra"]
    unknown["No se sabe: cierra, y<br/>lee el offset otra vez"]

    open --> read --> send
    send -->|"todas las respuestas correctas"| commit
    send -->|"un error, un número equivocado de filas,<br/>o la conexión se rompe"| undone
    commit -->|"COMMIT"| saved
    commit -->|"ROLLBACK, o un ERROR"| undone
    commit -->|"cualquier otra cosa"| unknown
    saved --> send
```

El cliente puede entrar con una contraseña, por `tremor_pg/scram`. Está probado que así ningún comando va al servidor antes de la firma correcta de este ([decisión 36](adr/0036-only-a-server-that-signs.es-419.md)). Con un PostgreSQL 19 real, una contraseña equivocada detiene al cliente después de un intento, y este no envía ninguna prueba a un servidor que no pide SCRAM. Si el programa quiere, el cliente también pide no leer tablas enteras, al entrar ([decisión 55](adr/0055-the-client-asks-not-to-read-whole-tables.es-419.md)). El programa también da las preguntas al abrir, y elige una por su nombre. Está probado que solo sale una pregunta de esa lista ([decisión 67](adr/0067-many-questions-by-their-names.es-419.md)). SIGTERM interrumpe la apertura y la pregunta en el momento, pero no una transacción, que termina por sí sola o por su tiempo límite. Las decisiones [28](adr/0028-commit-goes-alone.es-419.md) a [35](adr/0035-a-signal-does-not-stop-a-save.es-419.md) tienen los motivos.

### Cuando nadie sabe

Si algo se rompe mientras el `COMMIT` se está enviando, o antes de su respuesta, el cliente dice "no se sabe". Está demostrado que nunca dice "guardado" o "no guardado" en ese caso. Lo que sigue se vio con un PostgreSQL 19 real:

```mermaid
sequenceDiagram
    participant A as Primera conexión
    participant P as PostgreSQL
    participant B as Conexión nueva

    A->>P: El lote, y next de 0 a 3
    A->>P: COMMIT
    Note over A,P: La conexión se rompe: no se sabe
    B->>P: ¿Cuál es el offset?
    P->>B: 0
    B->>P: UPDATE … SET next = 3 WHERE next = 0
    Note over P,B: Espera a la primera
    P->>P: El primer COMMIT termina: next es 3
    P->>B: UPDATE 0
    Note over P,B: Ninguna fila tenía 0: no se guarda otra vez
```

La conexión nueva leyó un offset viejo, así que leerlo otra vez no dice cómo terminó el primer intento. Lo que resuelve es el `WHERE`: el segundo intento encuentra otro número, cambia 0 filas, y el cliente no envía su `COMMIT`. Si el primer intento no se hubiera guardado, el segundo habría pasado. En los dos casos, el lote queda allí una vez. El cliente rechaza el número equivocado de filas, y eso está demostrado. El `WHERE` está en el SQL del programa: el consumer en Rattle lo tiene en `rattle/consumer`, puesto a prueba con un PostgreSQL real ([decisión 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)).

## El consumer

El programa que une los dos clientes. Está en Rattle, y otros dos, en Python y en Go, siguen las mismas reglas para verificarlo. Solo uno corre a la vez.

```mermaid
flowchart TD
    start["Lee el offset y el último record<br/>en PostgreSQL"]
    same{"¿Kafka todavía tiene<br/>ese mismo record?"}
    check["Verifica cada record:<br/>guarda, rechaza o se detiene"]
    part["Una transacción: hasta 1.000 records,<br/>y el offset después de ellos"]
    again["Abre otra conexión<br/>y lee el offset otra vez"]
    stop["Se detiene, y dice por qué"]

    start -->|"nunca se guardó nada"| check
    start --> same
    same -->|"sí"| check
    same -->|"no: es otro log"| stop
    check --> part
    check -->|"versión desconocida, después<br/>de guardar todo lo anterior"| stop
    part -->|"guardado"| check
    part -->|"no guardado, pero puede pasar,<br/>o no se sabe"| again
    part -->|"un error que no pasa"| stop
    again -->|"está ahí, entera o<br/>hasta la mitad"| check
    again -->|"no está ahí"| part
    again -->|"otro programa<br/>cambió el offset"| stop
```

- **Al inicio,** le pide a Kafka el último `record` que se guardó, y no el próximo. Si el `record` que llega tiene otro offset, otra hora u otra clave, el log es otro, y el consumer se detiene ([41](adr/0041-the-consumer-recognizes-the-log.es-419.md)).
- **Cada parte** tiene hasta 1.000 `records`, y sus eventos, sus rechazos y su offset van en una transacción ([40](adr/0040-a-large-response-is-saved-in-parts.es-419.md)). El de Rattle tiene 8 segundos para todo el intento, con la conexión nueva ([59](adr/0059-the-eight-seconds-are-of-the-whole-try.es-419.md)).
- **Después de "no se sabe",** y de cualquier otra falla que puede pasar, decide el offset de la base de datos ([42](adr/0042-after-not-known-read-the-offset.es-419.md)). Los de Rattle y Python lo leen cada vez. El de Go solo lo hace cuando no sabe qué está guardado, porque el `WHERE` del comando rechaza un offset equivocado. Si un rechazo ya estaba ahí y el offset no cambió, es otro log con el mismo nombre, y el consumer se detiene ([47](adr/0047-a-row-that-is-already-there.es-419.md)).
- **En Rattle,** el offset de la base de datos y la posición del cliente de Kafka son dos números ([57](adr/0057-the-database-and-the-client-have-two-offsets.es-419.md)). Está probado que solo una respuesta de PostgreSQL cambia los dos, salvo en tres líneas que solo los tests ven. El log, las esperas al inicio y el final del programa solo tienen tests ([61](adr/0061-what-the-program-carries-to-the-next-part.es-419.md)).

La [página del consumer](consumer.es-419.md) tiene la configuración y todas las frases del log.

## La base de datos

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"
```

Cada programa tiene su propio usuario, con lo que su trabajo necesita y nada más. El de los consumers tiene también una configuración de cómo PostgreSQL planifica sus comandos ([ADR 62](adr/0062-general-plans-for-the-consumers.es-419.md)). El offset está en la base de datos, junto a los eventos ([ADR 5](adr/0005-the-offset-lives-with-the-data.es-419.md)).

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

## El servidor MCP

El programa que inicia un asistente de IA para preguntar sobre los terremotos. Son tres, en Rattle, Python y Go, con las mismas siete herramientas y el mismo SQL. Cada uno lee líneas de su entrada estándar, y escribe las respuestas en su salida estándar.

```mermaid
flowchart TD
    line["Llega una línea"]
    kind{"¿Qué pide?"}
    protocol["Responder, sin la base de datos"]
    values{"¿Cada valor está<br/>dentro de sus límites?"}
    wrong["Decir qué está mal"]
    ask["Una de las ocho consultas<br/>del contrato, con los<br/>valores separados del SQL"]
    answer["Entregar el texto que<br/>escribió PostgreSQL"]

    line --> kind
    kind -->|"el protocolo, o<br/>la lista de herramientas"| protocol
    kind -->|"una herramienta"| values
    values -->|"no"| wrong
    values -->|"sí"| ask --> answer
```

PostgreSQL escribe el texto de la respuesta, así que los tres dan los mismos bytes ([64](adr/0064-postgresql-writes-the-answer.es-419.md)). Si la conexión se cae, una pregunta se repite una vez ([66](adr/0066-a-question-is-repeated-once.es-419.md)). El de Rattle tiene su propio lector y escritor de JSON y su propio protocolo, y está probado que una pregunta solo va a PostgreSQL por una línea buena de la entrada. Los de Python y de Go usan la biblioteca oficial de cada lenguaje. La [página de los servidores](mcp.es-419.md) tiene las herramientas, los errores y cómo iniciar uno.

## El árbol del proyecto

Todas las carpetas de los dos primeros niveles, y los archivos que más importan. `scripts/check_docs.py` falla si falta una carpeta aquí, o si algo de aquí no existe.

```text
.claude/                 para los asistentes de IA
  skills/                las revisiones de este proyecto y las skills de Rattle
.github/                 lo que lee GitHub
  ISSUE_TEMPLATE/        avisa que no se lee ninguna issue
  workflows/             el CI
    ci.yml               las verificaciones de cada pull request
assets/                  el logo
docker/                  Kafka, PostgreSQL y las imágenes, solo en esta máquina
  consumer-go.Dockerfile la imagen del consumer en Go
  consumer-python.Dockerfile la imagen del consumer en Python
  consumer-rattle.Dockerfile la imagen del consumer en Rattle
  docker-compose.yml     las imágenes, los puertos y el tópico
  mcp-go.Dockerfile      la imagen del servidor MCP en Go
  mcp-python.Dockerfile  la imagen del servidor MCP en Python
  mcp-rattle.Dockerfile  la imagen del servidor MCP en Rattle
  postgres/              crea los tres usuarios de la base de datos
  rattle-compiler.Dockerfile el compilador de Rattle, para repetir las pruebas formales
  rattle-compiler.sh     corre las pruebas formales, dentro de esa imagen
docs/                    los textos, cada uno en tres idiomas
  adr/                   las decisiones, con sus motivos
  images/                los gráficos y la foto del artículo
  journal/               lo que pasó en cada fase
  consumer.md            la configuración y el log de los tres consumers
  data-model.md          cada tabla y columna
  mcp.md                 las tools, las respuestas y los errores de los servidores MCP
  message-format.md      el mensaje, byte por byte, y lo que se rechaza
  metrics.md             el tamaño y el costo de las pruebas formales
  plan.md                las fases, y lo que viene después
  poc-article.md         la historia del proyecto, contada por su responsable
  poc-report.md          el informe final
go/                      lo que verifica los programas en Rattle, en Go
  cmd/                   el consumer, el servidor MCP y un cliente para una captura
  internal/              sus partes: leer, verificar, guardar, responder y el log
measurements/            números en bruto y registros de lo que se midió
  phase-5/               la velocidad de los consumers
  phase-6/               el ensayo, con los servidores MCP
  phase-7/               las nueve ejecuciones de los tres consumers
notebooks/               mira los resultados de nuevo, con pandas
python/                  el producer, y lo que verifica los programas en Rattle
  migrations/            las tablas, un paso a la vez
  src/                   el producer, el consumer y el servidor MCP
  tests/                 sus tests, y los de los scripts
rattle/                  lo que tiene prueba formal
  consumer/              el consumer: partes, offset, configuración y programa
  event/                 lee cada mensaje, y guarda, rechaza o se detiene
  here/                  la primera prueba, un saludo por TCP
  json/                  lee y escribe JSON, para el servidor MCP
  line/                  el socket de los dos clientes, con límite de tiempo
  log/                   las líneas de log
  mcp/                   el servidor MCP: herramientas, preguntas, entrada, salida y programa
  tremor_kafka/          el cliente de Kafka: mensajes, CRC32C y el bucle
  tremor_mcp/            lee las líneas de un asistente de IA y escribe las respuestas
  tremor_pg/             el cliente de PostgreSQL: mensajes, contraseña y sesión
  wire/                  enteros y bytes, nunca más allá del final
scripts/                 las verificaciones y las capturas
  build_compiler_image.sh la imagen con el compilador
  build_rattle_image.sh  las dos imágenes en Rattle
  check_docs.py          los enlaces, los idiomas y este árbol
  check_go.sh            todas las verificaciones de Go
  check_rattle.sh        todas las pruebas formales, con el compilador
  compare_consumers.py   si los consumers dejan lo mismo
  compare_mcp.py         si los servidores MCP responden lo mismo
  rehearse.py            ejecuta y mide las imágenes de los tres consumers, con el catálogo entero
  rehearse_mcp.py        hace preguntas a los servidores MCP sobre el catálogo entero
site/                    el sitio, hecho a partir de estos textos
  src/                   los colores, y lo que comparten las páginas
  home.md                la página de inicio
testdata/                ejemplos que usan todos los lenguajes
  kafka-4.4.0/           los bytes de un Kafka real
  mcp-v1/                las preguntas y respuestas de los servidores MCP
  postgres-19.0/         los bytes de un PostgreSQL real
.env.example             la configuración, para copiar a .env
CLAUDE.md                las reglas del proyecto, y todos los comandos
README.md                por dónde empezar
```

## Lo que existe hoy

| Parte | Escrita en | Fase | Situación |
|---|---|---|---|
| Verificaciones de los textos y de los docs | Python | 1 | Lista |
| Las pruebas en un comando, y la búsqueda de huecos y axiomas | Bash y Python | 2 | Lista |
| Bytes en la red: enteros, varints, un lector que nunca pasa del final | Rattle | 2 | Probada |
| CRC32C de un record batch, con una tabla | Rattle | 2 | Probada |
| Encabezados de pedido y de respuesta, y ApiVersions v3 | Rattle | 2 | Probada, y puesta a prueba con un broker real |
| Metadata v4 y ListOffsets v1 | Rattle | 2 | Probada, y puesta a prueba con un broker real |
| `Record batch` v2, con su CRC32C | Rattle | 2 | Probada, y puesta a prueba con un broker real |
| Fetch v4 | Rattle | 2 | Probada, y puesta a prueba con un broker real |
| Kafka, PostgreSQL y las tablas | Docker y SQL | 1 | Lista |
| Producer | Python | 1 | Lista |
| Sitio | Astro y Starlight | 7, adelantada | Lista |
| Cliente de Kafka | Rattle | 3 | Probada, y puesta a prueba con un broker real |
| La biblioteca del socket de los dos clientes: abre, espera con límite de tiempo y cierra | Rattle | 4 | Probado, y puesto a prueba con el cliente de Kafka |
| Los mensajes de PostgreSQL, en bytes | Rattle | 4 | Demostrados, y puestos a prueba con los bytes de libpq y de un servidor real |
| Las reglas de una sesión con PostgreSQL, sin IO | Rattle | 4 | Demostradas, y puestas a prueba con las respuestas de un servidor real |
| Cliente de PostgreSQL | Rattle | 4 | Demostrado, y puesto a prueba con un servidor real que se detiene y muere |
| Las líneas de log de los programas | Rattle | 5 | Probado, y puesto a prueba con un pipe lleno, uno cerrado y un disco lleno |
| Los mensajes del tópico, de los bytes a los campos | Rattle | 5 | Probado, y puesto a prueba con los ejemplos compartidos y con el UTF-8 de Python |
| El validador, que guarda, rechaza o detiene | Rattle | 5 | Probado, y puesto a prueba con los `records` de los tres consumers |
| Lo que el consumer en Rattle guarda en PostgreSQL, en partes | Rattle | 5 | Los comandos están probados, y su SQL, puesto a prueba con un PostgreSQL real |
| Lo que el consumer en Rattle hace después de cada parte, y lo que le dice al cliente de Kafka | Rattle | 5 | Demostrado, sin IO |
| La configuración y las frases del log del consumer en Rattle | Rattle | 5 | La configuración está demostrada, y las frases, puestas a prueba con la página |
| Cómo el consumer en Rattle lee su offset, e intenta guardar una parte en 8 segundos | Rattle | 5 | Demostrado, y puesto a prueba con un PostgreSQL real detrás de una red mala |
| El programa del consumer en Rattle | Rattle | 5 | El camino del offset está demostrado, y el programa, puesto a prueba con Kafka y PostgreSQL reales. También mataron el programa, y sus servidores se detuvieron, murieron y se congelaron |
| Las verificaciones de cada record, para el consumer en Python | Python | 5 | Puestas a prueba con los ejemplos compartidos |
| Lo que el consumer en Python guarda en PostgreSQL, en partes | Python | 5 | Puesto a prueba con un PostgreSQL real |
| El programa del consumer en Python | Python | 5 | Puesto a prueba con Kafka y PostgreSQL reales, también detenidos y muertos |
| Las verificaciones de cada record y las líneas de log, para el consumer en Go | Go | 5 | Puestas a prueba con los ejemplos compartidos |
| Lo que el consumer en Go guarda en PostgreSQL, en partes | Go | 5 | Puesto a prueba con un PostgreSQL real |
| El programa del consumer en Go | Go | 5 | Puesto a prueba con un Kafka y un PostgreSQL reales, también detenidos y muertos |
| Las imágenes de los tres consumers | Docker | 5 | Puestas a prueba en contenedores reales, también detenidos y muertos. El CI prueba la pública del consumer en Rattle, y solo la máquina que tiene el compilador la construye |
| Las imágenes de los tres servidores MCP | Docker | 6 | Iguales al contrato, en un contenedor real. El CI prueba la pública del servidor en Rattle, como la de su consumer |
| Una imagen con el compilador, para repetir las pruebas formales | Docker | 5 | Todas las pruebas formales corrieron en ella, desde cero. El CI no la construye |
| La comparación de lo que dejan los consumers | Python | 5 | Los tres dejan lo mismo, también con el catálogo completo del USGS. También puesta a prueba con otros equivocados |
| El servidor MCP en Python | Python | 6 | Puesto a prueba con un PostgreSQL real, también con la conexión cortada y muda |
| La comparación de los servidores MCP | Python | 6 | Los tres responden como dice el contrato. También puesta a prueba con equivocados |
| El servidor MCP en Go | Go | 6 | Puesto a prueba con un PostgreSQL real, también con la conexión cortada y muda |
| La lectura y la escritura de JSON, para el servidor MCP en Rattle | Rattle | 6 | Probadas, con los textos siempre en UTF-8, y verificadas con ejemplos compartidos, con el JSON de Python y con un millón de listas, una dentro de otra |
| El protocolo MCP, para el servidor en Rattle: lo que pide cada línea, y la respuesta | Rattle | 6 | Probado, y verificado con las líneas de los clientes oficiales, las respuestas de nuestros servidores en Python y Go, y los modelos oficiales |
| Qué recibe, pregunta y dice cada herramienta del servidor MCP en Rattle, sin IO | Rattle | 6 | Probado, y verificado con los casos, las configuraciones y las frases del contrato |
| El servidor MCP en Rattle | Rattle | 6 | Probado, en el programa entero: una pregunta solo va a PostgreSQL por una línea buena de la entrada. Verificado con un PostgreSQL real, con las señales, y con una entrada y una salida que terminan o se traban |

Los motivos de cada elección están en las [decisiones](adr/README.es-419.md), y el orden del trabajo está en el [plan](plan.es-419.md).
