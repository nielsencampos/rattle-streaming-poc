# Plan

[English](plan.md) · [Português (Brasil)](plan.pt-BR.md) · **Español (Latinoamérica)**

Estado: **aprobado** por el responsable del proyecto el 23/12/2026. Las Fases 0 y 1 están listas, en la release [v0.0.0](https://github.com/nielsencampos/rattle-streaming-poc/releases/tag/v0.0.0), y las Fases 2 a 6 también están listas. Solo falta la Fase 7.
La versión final será la `v0.5.0`, con el nombre `Yes, it was myyyyyyy waaaaaaay!`.
Toda sesión de ejecución lee este archivo antes de empezar.

## Reglas para todas las fases

- Una branch y un pull request por cambio, siempre pequeños. Nada va directo a `main`. La descripción dice qué cambió y por qué. Solo el responsable del proyecto aprueba merges y tags.
- Todo archivo, clase y función tiene docstring, en inglés: `"""` en Python, `//!` y `///` en Rattle, un comentario al inicio de cada archivo AnTT y un comentario en cada definición y lema.
- Nada de `latest`: imágenes por tag y digest, paquetes por versión exacta, Rattle por commit.
- Ningún secreto en el repositorio, ningún SQL armado con textos, ninguna FFI, ningún `proved = False`, ningún axioma, ningún hueco (`?`) en una fase terminada.
- Antes de cada pull request: los ADR, el diario de la fase, las métricas de las pruebas formales y `docs/architecture.md`, en inglés, portugués y español.
- Números de los ADR: del 0001 al 0009 son de la Fase 0, del 0010 al 0013 son de la Fase 1, del 0014 al 0016 son de la Fase 2, del 0017 al 0027 son de la Fase 3, del 0028 al 0038 son de la Fase 4, del 0039 al 0063 son de la Fase 5, del 0064 al 0072 son de la Fase 6, y la Fase 7 empieza en 0073.
- Verificaciones: `bazel build` de todos los objetivos en Rattle, ruff, mypy, pytest con cobertura, codespell, LanguageTool.
- Las verificaciones de texto van primero: codespell y LanguageTool son lo primero que monta la Fase 1, antes de cualquier otro código, y también revisan los docs que ya existen.
- Dos skills de revisión, `ponytail-review` y `ponytail-audit`, están en `.claude/skills/`, adaptadas de Dummy User Manager a este stack. `ponytail-review` corre en cada pull request antes de que el responsable lo lea, y `ponytail-audit` corre al final de cada fase. En la Fase 7, las dos corren en cada pull request. Solo señalan problemas. La Fase 1 trae las dos, y la Fase 2 agrega lo que Rattle necesita.

## Fases

- [x] **0. Reconocimiento.** Rattle compilado en dos máquinas, tres de sus ejemplos y el de TCP probados formalmente, el diario. Lista el 23/12/2026 ([diario](journal/phase-0.es-419.md)).
- [x] **1. Infraestructura y producer.** Compose, migrations, producer, formato del mensaje en Python, catálogo de datos. Lista el 23/12/2026 ([diario](journal/phase-1.es-419.md)).
- [x] **2. Códec de Kafka** (Rattle). Primitivos, encabezados, las cuatro API, record batch v2, CRC32C. Lista el 24/12/2026 ([diario](journal/phase-2.es-419.md)).
- [x] **3. Cliente de Kafka** (Rattle). Capa de sockets, una partición, offset manual, prueba de integración. Se conecta a `127.0.0.1`, por IPv4, porque Docker no abre el puerto en `::1`. Quien usa la biblioteca nunca escribe el bucle: entrega qué hacer con un lote, y la biblioteca busca, espera, se reconecta y se detiene bien. Sus reglas están [abajo](#reglas-del-cliente-de-kafka). Lista el 24/12/2026 ([diario](journal/phase-3.es-419.md)).
- [x] **4a. Códec, sesión y cliente de PostgreSQL** (Rattle). Mensajes, protocolo extendido, estados de la transacción, errores, y el cliente en un socket real, todavía sin contraseña. Lista el 25/12/2026 ([diario](journal/phase-4.es-419.md)).
- [x] **4b. SCRAM-SHA-256** (Rattle). SHA-256, HMAC, PBKDF2, Base64, el intercambio de mensajes, prueba de integración. Una contraseña equivocada detiene al cliente: no lo intenta de nuevo. Lista el 25/12/2026 ([diario](journal/phase-4.es-419.md)).
- [x] **5. Consumer de terremotos** (Rattle). Primero, una biblioteca pequeña para las [líneas de log](#decisiones). Después, el validador, que también rechaza un texto con el carácter cero (U+0000), porque PostgreSQL no lo acepta, una transacción por lote, prueba de caída, consultas SQL y una migration con las [horas de llegada](#horas-de-llegada). Corre como servicio: arranca con un comando, queda activo y, al recibir SIGTERM, termina el lote y sale. Siempre exige la contraseña de PostgreSQL: si falta o está vacía en la configuración, se detiene con un error claro antes de abrir una conexión. Dos pruebas más: un `record` sin hora, enviado a propósito, porque nuestro producer siempre envía una, y cuántos eventos por segundo guarda en las tablas de verdad, con terremotos reales, para preparar la comparación de la Fase 7. Los consumers en Python y en Go también entran en esta fase, para [verificar el de Rattle](#tres-consumers-que-se-verifican). El último paso es un [ensayo de la Fase 7](#un-ensayo-de-la-fase-7). Lista el 28/12/2026 ([diario](journal/phase-5.es-419.md)).
- [x] **6. Servidores MCP** (Rattle, Go y Python, solo lectura). Tres servidores con las mismas tools. El de Rattle habla por la entrada y la salida estándar, y necesita un lector y un escritor de JSON nuestros, con pruebas formales y sin recursión, y un cliente de PostgreSQL que acepte más de una pregunta por conexión. Por probar: sea lo que sea que mande el asistente, solo envía a PostgreSQL las consultas que están escritas en él. Los de Go y de Python usan la biblioteca oficial de cada lenguaje. El [orden](#el-orden-de-la-fase-6) dice qué viene y cuándo. El último paso es un [ensayo](#un-ensayo-de-los-servidores-mcp). Hecha el 29/12/2026 ([diario](journal/phase-6.es-419.md)).
- [ ] **7. Entrega.** [Informe y artículo](#el-informe-final), velocidad de los tres consumers lado a lado, los README, notas de la versión, revisión final del catálogo de datos. El código, las pruebas y las imágenes están congelados ([ADR 73](adr/0073-nothing-that-runs-changes.es-419.md)), y cada pull request pasa por las dos revisiones, `ponytail-review` y `ponytail-audit`. El sitio se adelantó, justo después de la Fase 0 ([diario](journal/phase-7.es-419.md)).

## Lo que encontró el reconocimiento

### Rattle, commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`

- Es el único commit, sin tag. No encontramos un binario listo ni una imagen oficial.
- El bootstrap usa Cargo y AnTT, no Bazel. Su README pide 32 GiB de memoria y habla de 4 a 6 horas en 12 núcleos. Usar el compilador ya terminado pide 16 GiB, AVX2 y cerca de 10 GB de disco.
- El mini PC del responsable (Linux, Ryzen 5 7430U con 6 núcleos y 12 hilos, 61 GiB de memoria) cumple con eso, con más de 300 GB libres en disco. Construyó el compilador de las Fases 2 a 6 en 3 h 42 min 48 s, en `~/rattle`, fuera del proyecto.
- TCP no necesita FFI. `std::os::linux` envuelve `socket`, `connect`, `read`, `write` y `close`, y sus contratos dicen los bytes exactos que cada llamada envió y recibió. `specs/Allows.antt` limita las llamadas que puede hacer un módulo.
- `std::net::TcpStream` no tiene contrato sobre sus bytes y necesita `#[unconfined]`. Por eso, los clientes usan las llamadas directas.
- Los códecs y las máquinas de estados pueden ser `#[total]`: nunca entran en pánico y siempre terminan. El código que hace E/S no puede ser total.
- `rattle/logic/semantics/denotation/src/Sha256.antt` tiene la ronda y la expansión del mensaje de SHA-256 como especificación (Apache-2.0: conserva el aviso de licencia si lo copias). El ejemplo de zlib no tiene CRC32C.
- Un programa verificado todavía puede abortar por falta de pila o de heap. No se afirma nada sobre el tiempo de ejecución, así que no se prueba que SCRAM sea de tiempo constante.

### Kafka 4.4.0 (`apache/kafka:4.4.0`)

| API | El broker acepta | Flexible desde |
|---|---|---|
| ApiVersions | 0 a 5 | 3 |
| Metadata | 0 a 13 | 9 |
| ListOffsets | 1 a 11 | 6 |
| Fetch | 4 a 18 | 12 |

- El encabezado de la respuesta de ApiVersions es siempre v0, incluso cuando su cuerpo es flexible.
- El CRC32C cubre todo lo que viene después del campo CRC. El byte magic se lee antes.
- Un batch puede quedar vacío después de la compactación, y los batches de control nunca llegan a la aplicación.

### PostgreSQL 19.0

- El protocolo 3.0 sigue siendo aceptado, y libpq todavía lo pide de forma predeterminada. Usamos el 3.0.
- Después de un error, el servidor descarta mensajes hasta `Sync` y responde a cada `Sync` con exactamente un `ReadyForQuery`.
- SCRAM-SHA-256 usa 4096 iteraciones de forma predeterminada. El servidor ignora el nombre de usuario dentro del mensaje SCRAM.

### Feed del USGS, medido el 23/12/2026

- Todos los feeds de resumen se actualizan cada minuto, con `cache-control: max-age=60`.
- En los últimos 30 días (10 820 eventos), la última actualización llegó más de 1 hora después del evento en el 76,7 % de ellos, más de 24 horas en el 53,0 % y más de 7 días en el 20,0 %.
- El `id` es el preferido y puede cambiar con el tiempo. `ids` los lista todos, y 1370 eventos tenían más de uno.
- 3 eventos no tenían magnitud y 2 no tenían lugar. 310 lugares tenían texto fuera de ASCII, y casi todos tienen comas.
- Observado: magnitud de -1,33 a 7,4 y profundidad de -3,44 a 662,493 km. El USGS da [-1, 10] y [0, 1000] como típicos, no como límites.
- Las coordenadas vienen con hasta 13 decimales, así que el producer tiene que redondearlas.

## Decisiones

1. **Nombres:** `tremor_kafka` y `tremor_pg`.
2. **Mensaje** ([formato](message-format.es-419.md)): un registro binario con versión, big-endian, solo con enteros: `updated` y `time` (i64, ms), latitud y longitud (i32, millonésimas de grado), profundidad (i32, metros), magnitud (i16, centésimas, con un flag para ausente) y, después, textos en UTF-8 con su tamaño al inicio (ID del evento, otros ID, lugar, tipo de magnitud, tipo de evento, estado, red).
3. **Versiones de Kafka:** ApiVersions v3, Metadata v4, ListOffsets v1, Fetch v4.
4. **Autenticación:** SCRAM-SHA-256, en una fase propia (4b). Contraseñas en ASCII imprimible, donde SASLprep no cambia nada.
5. **Alcance de PostgreSQL:** como en el brief, sin COPY, que no tiene `ON CONFLICT`. Los enteros y las fechas viajan en formato binario.
6. **MCP:** tools elegidas, ninguna tool de SQL libre, las mismas en los tres servidores. El de Python usa `mcp` 2.4.1, y el de Go usa `modelcontextprotocol/go-sdk` 1.9.1. Los tres responden en la versión 2026-07-28 del protocolo, que no tiene intercambio de apertura, y en la 2025-11-25, que sí lo tiene. Las decisiones del de Rattle son los ADR 67 a 72.
7. **Biblioteca del producer:** `confluent-kafka` 2.16.2, `compression.type=none`, y `compression.type=uncompressed` en el tópico.
8. **Feed:** `all_day` cada minuto y `all_week` cada hora. El producer omite un par (`id`, `updated`) que ya envió.
9. **Cambios de ID:** la fila con el ID anterior se marca con `superseded_by`, en la misma transacción.
10. **Límites:** latitud ±90, longitud ±180, profundidad de -10 a 1000 km, magnitud de -3 a 10. Un evento sin magnitud se rechaza, con el motivo.
11. **CI:** Python, docs y sitio en GitHub. Las pruebas formales en Rattle corren donde se compiló el compilador, y su salida va en el pull request. La Fase 2 trae un solo comando, `scripts/check_rattle.sh`, que compila y prueba formalmente todo lo que está en Rattle en el mini PC y escribe el resumen para pegar ahí: el resultado, el tiempo, el commit de Rattle y el SHA-256 del compilador. Una medición al final de la Fase 2 mantuvo esto ([ADR 8](adr/0008-proofs-run-outside-github.es-419.md)). Cuando la imagen con los programas en Rattle compilados esté publicada, el CI también los corre contra un Kafka y un PostgreSQL reales, y falla si la imagen no se hizo de ese código. Desde la Fase 6, esa comparación deja fuera `rattle/json`, `rattle/tremor_mcp` y `rattle/mcp`, que el consumer no usa, y un test falla si empieza a usarlos. Las pruebas formales siguen en el mini PC. Una imagen con el compilador listo permite que cualquier persona repita las pruebas formales en su propia máquina, sin construirlo ([ADR 63](adr/0063-an-image-with-the-compiler.es-419.md)). El mantenedor la publicó en la Fase 5, con las imágenes de los consumers. La Fase 7 usa las de la Fase 6, sin cambios ([ADR 73](adr/0073-nothing-that-runs-changes.es-419.md)).
12. **Líneas de log:** las bibliotecas no escriben ninguna. Cada falla es un error con su propio caso y sus valores, y el cliente avisa lo que ocurre, como una conexión perdida. Solo los programas escriben líneas de log: el consumer de la Fase 5 y el servidor MCP en Rattle, con una biblioteca pequeña, `rattle/log`. Cada línea tiene la hora, un nivel, como información, aviso o error, y lo que ocurrió: un lote guardado, una conexión perdida, un evento rechazado. Un texto que viene de afuera nunca puede empezar otra línea. Las líneas van a la salida de error, porque la salida estándar de un servidor MCP es de su protocolo, y Docker las guarda en archivos. Los programas en Python y en Go escriben las mismas líneas con lo que ya viene en cada lenguaje. El de Go usa `log/slog`. El productor en Python usa `logging`, pero su consumer escribe cada línea por sí mismo, porque una línea no puede hacerlo esperar ([ADR 45](adr/0045-one-line-that-may-be-lost.es-419.md)). Ningún log lleva una contraseña ni un mensaje de SCRAM, y un log que falla no detiene el consumer ni pierde un evento.

### Tres consumers que se verifican

Una prueba formal solo cubre lo que dice su especificación: si la especificación está mal, la prueba pasa de todos modos. Por eso los consumers en Python y en Go, que eran de la Fase 7, entran en la Fase 5, mientras se hace el de Rattle. La Fase 7 conserva las medidas de velocidad.

- **Escritos a partir de los textos:** cada uno parte de las decisiones, del [formato del mensaje](message-format.es-419.md) y del [modelo de datos](data-model.es-419.md), sin leer el código de los otros dos. Lo que los textos no dejan claro es una pregunta para el responsable del proyecto, y la respuesta va a los textos.
- **Los mismos motivos:** el primero que se haga escribe la lista de motivos para rechazar un mensaje y el orden de las verificaciones, para los tres. Un mensaje con dos defectos tiene que dar el mismo motivo en cada uno.
- **El mismo test:** los tres leen el mismo tópico, con mensajes buenos, mensajes que se deben rechazar e ID que cambian, cada uno en un PostgreSQL vacío. Al final, las tablas tienen que ser iguales, menos `ingested_at` y `rejected_at`, que son la hora en que se guardó. Con un mensaje de versión desconocida, los tres tienen que detenerse en el mismo offset.
- **El orden:** primero el de Python, porque el proyecto ya tiene los tests para él, y después el de Go. Ninguno de los dos espera al de Rattle.
- **Lo que esto no dice:** el mismo asistente de IA escribe los tres, y puede cometer el mismo error en todos. Es una verificación más, y no una prueba formal.

### Un ensayo de la Fase 7

La Fase 7 mide la velocidad de los tres consumers. Antes de que termine la Fase 5, cada uno corre una vez, casi como va a correr allá, para que lo que hay que cambiar aparezca mientras el código todavía se está haciendo.

- **Antes, una revisión de todo.** Cuando los tres consumers estén listos y dejen las mismas tablas, `ponytail-audit` lee el proyecto entero, y pull requests pequeños corrigen lo que encuentre. El SQL de los tres se comparó antes, el 26/12/2026: el responsable del proyecto decidió que todos usan el mismo comando de los ID, el de Rattle, que fue el más rápido. Solo después vienen las imágenes Docker, cada una revisada en su pull request.
- **Los comentarios de Rattle, con el formato de los de Python.** En la misma etapa, cada `///` con una lista pasa a tener `Args:`, `Returns:` y `Raises:`, en bloques, en todos los paquetes de `rattle/`. Lo que no tiene un nombre así en Python, como las llamadas al sistema y lo que no está demostrado, recibe su propio bloque. Solo cambian los comentarios: ni el código, ni los contratos, ni las demostraciones, y después todo se demuestra de nuevo. Empieza por un archivo, para ver si `rattle_format` mantiene los bloques, y `CLAUDE.md` recibe la regla en el mismo pull request.
- **Un árbol del proyecto, en `docs/architecture.md`.** También en esta etapa, con todas las carpetas de los dos primeros niveles y los archivos que más importan, cada uno con una frase que dice para qué sirve. No son todos los archivos: una lista completa queda vieja con cada pull request. `check_docs.py` falla si el árbol nombra algo que no existe, o si deja fuera una de esas carpetas. Quien cree, mueva o borre una carpeta o un archivo del árbol lo actualiza en el mismo pull request, y `CLAUDE.md` recibe esa regla.
- **Como en la Fase 7:** uno a la vez, en el mini PC, cada uno en su contenedor con 2 CPU y como máximo 16 GiB de memoria. Hay un PostgreSQL y una sola base de datos, con los esquemas `go_1`, `python_1` y `rattle_1`, y se reinicia antes de cada ejecución.
- **La carga:** el catálogo histórico completo del USGS, hasta el día de la descarga. Se descarga una vez y se guarda en un archivo, fuera de Git, y el repositorio tiene su SHA-256 y el programa que lo descarga. Los mismos mensajes van a los tres, y el tópico se llena antes, así que el final es el mismo para todos. Nada nuevo entra durante una ejecución.
- **Antes de medir:** `SHOW plan_cache_mode`, preguntado como `tremor_consumer`, tiene que responder `force_generic_plan`, o la ejecución se detiene. Sin eso, PostgreSQL gasta buena parte del tiempo en rehacer planes ([ADR 62](adr/0062-general-plans-for-the-consumers.es-419.md)).
- **Las medidas:** eventos guardados por segundo, tiempo de CPU, pico de memoria y bytes escritos en el disco.
- **Los archivos que quedan:** el registro completo de cada consumer, comprimido, y los números en bruto, en `measurements/phase-5/`, en este repositorio. Nadie los edita después de la ejecución.
- **Pasa si** no aparece ningún error extraño, los tres dejan las mismas tablas, menos las horas en que se guardaron, el conteo de cada log es el de sus tablas, y cada registro del tópico está en las tablas de cada uno, guardado o rechazado, una vez. Solo con tablas iguales no se vería un registro que los tres perdieron. Cuando un tiempo es muy diferente de los otros, se busca la causa, y no tiene que quedar igual: puede ser el resultado. Lo que hubo que cambiar se vuelve una lista, en el diario.
- **Las tablas quedan para una revisión,** en un PostgreSQL que es solo del ensayo. Un notebook de Jupyter, en `notebooks/`, las mira de nuevo con pandas: la forma de cada tabla, las filas lado a lado por su clave de negocio, las pérdidas, el tiempo total y el tiempo de cada lote. La Fase 7 compara sus tablas con SQL, sin él ([ADR 73](adr/0073-nothing-that-runs-changes.es-419.md)).
- **Si una imagen tiene que cambiar,** el trabajo vuelve atrás: corregir, revisar, hacer la imagen de nuevo y probar. Si el cambio puede afectar las medidas, los tres se ejecutan de nuevo, y no solo el que cambió.
- **Lo que decide para la Fase 7:** cuánto tarda cada ejecución con todo y, con eso, si la carga necesita un corte, y dónde. **Decidido el 28/12/2026: el catálogo completo, sin corte.** Cada ejecución tarda unos 20 minutos ([diario](journal/phase-5.es-419.md)).
- **Lo que queda para la Fase 7:** las tres ejecuciones de cada uno con el orden cambiado, los servidores MCP y el informe.
- **Lo que esto no dice:** cuál es el más rápido. Es una ejecución de cada uno, y el diario da los números con ese aviso.

### Reglas del cliente de Kafka

- **Ningún bucle para quien la usa.** La biblioteca se encarga de él. Quien la usa entrega una función, que recibe los `records` y responde si los guardó. El cliente solo avanza después de un sí. Cómo queda esto en Rattle está en el [ADR 17](adr/0017-the-function-says-how-far-it-saved.es-419.md).
- **Puntos de control por tiempo o tamaño.** Quien la usa elige cuánto esperar y cuántos bytes juntar, por ejemplo 5 segundos o 1 MB, y lo que llegue primero activa el guardado. El propio Kafka hace esto, con `max_wait_ms` y `min_bytes` de Fetch. Los `records` y el próximo offset se guardan juntos, nunca el offset solo por el reloj. Los valores recomendados están en el [ADR 19](adr/0019-checkpoints-that-kafka-waits-for.es-419.md).
- **"Guardado" quiere decir guardado.** La peor falla aquí es un offset que avanza sin que los datos se hayan escrito. El cliente cree en la respuesta de la función, así que el consumer de la Fase 5 se protege de tres formas. Lee la respuesta a `COMMIT`, porque PostgreSQL responde `ROLLBACK`, sin ningún error, cuando algo en la transacción había fallado. Escribe el nuevo offset solo si el de la base de datos sigue siendo el último que confirmó, y se detiene si no lo es. Y, si la conexión se cae antes de la respuesta a `COMMIT`, lee de nuevo el offset de la base de datos antes de decirle algo al cliente. Esa lectura sola no basta, porque todavía puede dar el offset viejo: lo que protege los datos es la segunda forma ([ADR 35](adr/0035-a-signal-does-not-stop-a-save.es-419.md)).
- **Solo lo que se pidió.** Kafka manda lotes enteros, así que el cliente omite los `records` anteriores al offset que pidió y oculta los lotes de control. El próximo offset sale del lote, y no de su último `record` ([ADR 16](adr/0016-the-codec-reads-all-the-client-chooses.es-419.md)).
- **Detenerse y avisar, nunca omitir en silencio.** El cliente se detiene con un error si el offset guardado apunta a una parte del log que Kafka ya descartó, si un lote está dañado o si solo llega un lote cortado. No salta a otro offset por su cuenta ni repite el mismo pedido para siempre.
- **La red es otra historia.** Cuando la conexión se cae o el broker no responde, se reconecta, esperando más cada vez, y sigue desde el mismo offset.
- **Un límite para cada mensaje.** El tamaño que declara el broker se compara con un máximo antes de reservar memoria para él.
- **Otro log debajo del mismo offset.** Si el tópico se crea de nuevo, o si Kafka pierde el final del log, y el log después supera el offset guardado, el cliente pierde `records` sin ningún aviso ([ADR 22](adr/0022-where-the-client-connects-and-starts.es-419.md)). Al inicio, el consumer busca esto, y se detiene ([ADR 41](adr/0041-the-consumer-recognizes-the-log.es-419.md)).
- **La hora de cada `record`.** El cliente la entrega junto con el `record`, porque el consumer la guarda. La Fase 5 la necesita.
- **Una parada limpia.** Al recibir SIGTERM, termina los `records` que ya entregó, cierra la conexión y sale.

### Tools del MCP

`search_earthquakes` (período, región, magnitud, límite), `largest_earthquakes` (días, límite), `get_earthquake`, `earthquake_revisions`, `earthquake_counts` (por día o rango de magnitud), `list_rejected_events`, `data_freshness`.

- **La región** es una caja: la menor y la mayor latitud y longitud. No hay búsqueda por el texto del lugar.
- **Solo `earthquake`** cuenta en `largest_earthquakes` y en `earthquake_counts`, ya que la tabla también tiene explosiones y voladuras de cantera. `search_earthquakes` trae todos los tipos, y dice cuál es el de cada evento.
- **Las mismas reglas en los tres servidores.** Las bibliotecas de Go y de Python verifican los valores y escriben los errores de maneras diferentes, así que cada servidor verifica los valores por su cuenta. El contrato tiene los límites, las respuestas y los errores.

### El orden de la Fase 6

Un pull request para cada línea. Después del contrato, el trabajo en Python, en Go y en Rattle puede avanzar al mismo tiempo, en sesiones separadas. Lo que es en Rattle se hace en la máquina que tiene el compilador.

1. **El contrato:** `docs/mcp.md`, con los ejemplos en `testdata/`, y las decisiones, a partir del ADR 64.
2. **El servidor en Python,** y el programa que les pregunta lo mismo a los tres y compara las respuestas.
3. **El servidor en Go.**
4. **El cliente de PostgreSQL en Rattle, con más de una pregunta.** Cambia el consumer, así que necesita una nueva imagen pública de él. La imagen se hace del commit del pull request, después de las demostraciones, y el responsable del proyecto la publica. Su digest entra en el mismo pull request, y solo entonces viene el merge.
5. **El JSON en Rattle,** en `rattle/json`.
6. **El protocolo en Rattle,** en `rattle/tremor_mcp`: una biblioteca que no sabe nada de terremotos.
7. **El servidor en Rattle,** en `rattle/mcp`: primero lo que decide, sin entrada ni salida, y después el programa.
8. **Una revisión de todo,** con `ponytail-audit`, como antes del ensayo de la Fase 5. Después, unos pull requests pequeños corrigen lo que encuentre.
9. **Las imágenes,** ya con esas correcciones: las de los tres servidores, y nuevas de los consumers en Go y en Python.
10. **El ensayo.** Primero los consumers llenan las tablas, en el orden Rattle, Python y Go, y después los servidores responden.

### Un ensayo de los servidores MCP

Antes de que termine la Fase 6, los tres servidores responden las mismas preguntas, casi como en la Fase 7, para que lo que hay que cambiar aparezca mientras el código todavía se está haciendo.

- **Los datos:** las tablas que los consumers dejan con el catálogo completo del USGS, 4.762.990 eventos. La base de datos es solo del ensayo, y los servidores entran como `tremor_mcp`.
- **Antes, el tiempo de las consultas.** Cada consulta de `tremor_mcp` se detiene después de 5 segundos, y no hay índice por fecha ni por magnitud. El SQL se mide con el catálogo completo antes de quedar definitivo. Un índice nuevo también pesaría en los consumers, así que es una decisión del responsable del proyecto.
- **Primero, sin IA.** Un script les hace las mismas preguntas a los tres, en las dos versiones del protocolo. Las respuestas tienen que ser iguales, e iguales a las de una consulta SQL escrita aparte.
- **Preguntas equivocadas a propósito:** un terremoto que no existe, un valor fuera de los límites, SQL en el lugar de un valor, una tool que no existe, un JSON roto y una línea muy grande. Cada una recibe un error claro o una lista vacía, y el servidor sigue o sale, como dice el contrato.
- **Caídas:** PostgreSQL se detiene y vuelve entre dos preguntas, y en medio de una.
- **Después, con un asistente de IA,** las preguntas que tiene el [informe](#el-informe-final). El responsable del proyecto las hace, y las conversaciones quedan guardadas.
- **Las medidas:** el tiempo de cada respuesta, y el pico de memoria de cada servidor.
- **Los archivos que quedan:** las preguntas, las respuestas y los números en bruto, en `measurements/phase-6/`. Nadie los edita después de la ejecución.
- **Pasa si** las respuestas sin IA son todas iguales y correctas, no aparece ningún error extraño, y las tablas son las mismas antes y después. Cuando el asistente responde mal, se busca la causa: el servidor, la descripción de la tool o el modelo.
- **Si algo tiene que cambiar,** el trabajo vuelve atrás, y los tres responden de nuevo.
- **Lo que esto no dice:** cuál es el más rápido, ni que un asistente siempre entiende las respuestas.

## Schema

```sql
CREATE TABLE earthquakes (
    event_id      text PRIMARY KEY,
    occurred_at   timestamptz NOT NULL,
    updated_at    timestamptz NOT NULL,
    latitude      numeric(8, 6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude     numeric(9, 6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    depth_km      numeric(7, 3) NOT NULL CHECK (depth_km BETWEEN -10 AND 1000),
    magnitude     numeric(4, 2) NOT NULL CHECK (magnitude BETWEEN -3 AND 10),
    magnitude_type text,
    event_type    text NOT NULL,
    status        text NOT NULL,
    network       text NOT NULL,
    place         text,
    superseded_by text
);

COMMENT ON TABLE earthquakes IS
    'One row per earthquake, with the latest version that the USGS published.';
COMMENT ON COLUMN earthquakes.event_id IS
    'USGS id of the event, the preferred one when it was read. Also the key of the Kafka message.';
COMMENT ON COLUMN earthquakes.occurred_at IS
    'When the earthquake happened, in UTC.';
COMMENT ON COLUMN earthquakes.updated_at IS
    'When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse.';
COMMENT ON COLUMN earthquakes.latitude IS
    'Latitude of the epicenter in decimal degrees (WGS84). Negative is south.';
COMMENT ON COLUMN earthquakes.longitude IS
    'Longitude of the epicenter in decimal degrees (WGS84). Negative is west.';
COMMENT ON COLUMN earthquakes.depth_km IS
    'Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano.';
COMMENT ON COLUMN earthquakes.magnitude IS
    'Magnitude that the USGS considers official. Very small earthquakes have a negative one.';
COMMENT ON COLUMN earthquakes.magnitude_type IS
    'Method used to calculate the magnitude, such as ml, md or mww. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.event_type IS
    'Kind of seismic event, such as earthquake, quarry blast or explosion.';
COMMENT ON COLUMN earthquakes.status IS
    'Review state given by the USGS: automatic (not checked by a person) or reviewed.';
COMMENT ON COLUMN earthquakes.network IS
    'Code of the seismic network that is the preferred source, such as us, ak or nc.';
COMMENT ON COLUMN earthquakes.place IS
    'Text that describes a place near the event. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.superseded_by IS
    'Id that replaced this one, when the USGS changed the preferred id. Null while this row is current.';

CREATE TABLE earthquake_revisions (
    event_id   text NOT NULL,
    updated_at timestamptz NOT NULL,
    magnitude  numeric(4, 2) NOT NULL,
    status     text NOT NULL,
    PRIMARY KEY (event_id, updated_at)
);

COMMENT ON TABLE earthquake_revisions IS
    'One row per version of an event that the consumer read, to show how its magnitude changed.';
COMMENT ON COLUMN earthquake_revisions.event_id IS
    'USGS id that the event had in this version.';
COMMENT ON COLUMN earthquake_revisions.updated_at IS
    'When the USGS published this version, in UTC.';
COMMENT ON COLUMN earthquake_revisions.magnitude IS
    'Magnitude in this version.';
COMMENT ON COLUMN earthquake_revisions.status IS
    'Review state in this version: automatic or reviewed.';

CREATE TABLE rejected_events (
    topic         text NOT NULL,
    partition_id  integer NOT NULL,
    record_offset bigint NOT NULL,
    reason        text NOT NULL,
    payload       bytea NOT NULL,
    rejected_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (topic, partition_id, record_offset)
);

COMMENT ON TABLE rejected_events IS
    'One row per Kafka record that the validator refused, kept so that nothing disappears in silence.';
COMMENT ON COLUMN rejected_events.topic IS
    'Kafka topic of the record.';
COMMENT ON COLUMN rejected_events.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN rejected_events.record_offset IS
    'Offset of the record in the partition. With the topic and the partition, it identifies the record.';
COMMENT ON COLUMN rejected_events.reason IS
    'Why it was refused, such as a missing magnitude or a latitude out of range.';
COMMENT ON COLUMN rejected_events.payload IS
    'Value of the record, byte for byte as it came from Kafka.';
COMMENT ON COLUMN rejected_events.rejected_at IS
    'When the transaction that refused it started, in UTC.';

CREATE TABLE consumer_offsets (
    topic        text NOT NULL,
    partition_id integer NOT NULL,
    next_offset  bigint NOT NULL,
    PRIMARY KEY (topic, partition_id)
);

COMMENT ON TABLE consumer_offsets IS
    'Where the consumer resumes in each partition. It changes in the same transaction as the events. The MCP user cannot read it.';
COMMENT ON COLUMN consumer_offsets.topic IS
    'Kafka topic.';
COMMENT ON COLUMN consumer_offsets.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN consumer_offsets.next_offset IS
    'Offset of the next record to read: every record before it is already saved or refused.';

ALTER TABLE earthquake_revisions
    ADD COLUMN published_at timestamptz NOT NULL,
    ADD COLUMN ingested_at  timestamptz NOT NULL DEFAULT now();

COMMENT ON COLUMN earthquake_revisions.published_at IS
    'When the producer sent this version to Kafka, in UTC. It is the time that the record carries.';
COMMENT ON COLUMN earthquake_revisions.ingested_at IS
    'When the transaction that saved this version started, in UTC.';

ALTER TABLE consumer_offsets
    ADD COLUMN last_record_offset  bigint NOT NULL,
    ADD COLUMN last_record_time_ms bigint,
    ADD COLUMN last_record_key     bytea;

COMMENT ON COLUMN consumer_offsets.last_record_offset IS
    'Offset of the last record before next_offset, saved or refused. When the consumer starts, it reads that record again, to know that the log is the same.';
COMMENT ON COLUMN consumer_offsets.last_record_time_ms IS
    'Time of the last record, in milliseconds since 1970, as it came from Kafka. Null when the record has none.';
COMMENT ON COLUMN consumer_offsets.last_record_key IS
    'Key of the last record, byte for byte as it came from Kafka. Null when the record has none.';

ALTER TABLE consumer_offsets
    ADD CONSTRAINT consumer_offsets_follow CHECK (next_offset = last_record_offset + 1);

CREATE INDEX earthquakes_superseded_by_idx ON earthquakes (superseded_by)
    WHERE superseded_by IS NOT NULL;
```

- Toda tabla y toda columna tiene un `COMMENT ON`, así que la descripción vive en la base de datos. Una prueba falla cuando falta alguna.
- El upsert solo sobrescribe cuando el nuevo `updated_at` es más reciente.
- Una vista, `current_earthquakes`, deja fuera las filas con `superseded_by`. La fila con el `updated_at` más reciente es la actual, sea cual sea el orden de llegada ([ADR 6](adr/0006-an-event-may-change-its-id.es-419.md)).
- Los dos `offsets` de una fila se siguen, y la tabla rechaza cualquier otra fila ([ADR 60](adr/0060-the-two-offsets-follow-each-other.es-419.md)). Con un hueco entre ellos, un consumer podría dejar registros afuera sin avisar.
- El offset avanza con `UPDATE ... WHERE next_offset = <el que se leyó>`. Si no cambia ninguna fila, otro consumer llegó antes, y la transacción se deshace.
- Migrations: Alembic 1.20.1 con SQL puro, como en Dummy User Manager.

### Horas de llegada

La Fase 5 agrega dos columnas a `earthquake_revisions`, en una migration nueva, antes de la primera fila del consumer:

- `published_at timestamptz NOT NULL`: cuándo el producer mandó esta versión a Kafka. Es la hora que el `record` ya trae.
- `ingested_at timestamptz NOT NULL DEFAULT now()`: cuándo empezó la transacción que guardó esta versión. PostgreSQL la completa, así que el consumer no puede olvidarla.

Si la misma versión llega otra vez, la fila no cambia: vale la primera llegada. Junto con `updated_at`, dicen de quién es la demora: hasta `published_at`, del feed y del producer; de ahí a `ingested_at`, de Kafka y del consumer.

### Catálogo de datos

`docs/data-model.md`, en los tres idiomas, según el modelo del que tiene Dummy User Manager. La Fase 1 lo crea junto con las migrations, cada fase que cambia el schema lo actualiza, y la Fase 7 lo revisa.

- **Cada tabla:** qué es una fila, quién la escribe y cuándo cambia o desaparece.
- **Cada columna:** tipo, si puede quedar vacía y qué significa el vacío, valor predeterminado, unidad, límites y de dónde viene el valor (el campo del USGS, Kafka o el consumer). El texto empieza con el `COMMENT ON` de la columna.
- **También:** índices y claves con el motivo de cada uno, el diagrama ER y qué usuario de la base de datos puede leer o escribir cada tabla.
- **Una prueba** compara la página con la base de datos migrada, en los tres idiomas, para que no envejezca en silencio.

## Carpetas

El [árbol del proyecto](architecture.es-419.md#el-árbol-del-proyecto) tiene las carpetas de hoy. Todavía están por llegar: `measurements/phase-7/`, `docs/poc-report.md` y `docs/poc-article.md`.

## El informe final

La Fase 7 escribe `docs/poc-report.md`, con:

- **Qué detectó cada capa:** las pruebas formales, los defectos plantados a propósito, los tests, la revisión entre dos sesiones y el responsable del proyecto, con los ejemplos de los diarios. Y también lo que una capa dejó pasar.
- **Rattle, Go y Python, lado a lado:** tres consumers leen el mismo tópico y guardan en la misma base de datos de PostgreSQL, cada uno en su esquema, con los mismos límites para cada lote. La carga son terremotos reales del catálogo histórico del USGS, porque el feed es demasiado pequeño. Se descarga una vez y se guarda en un archivo, porque el USGS revisa sus eventos. Solo se mide el camino completo, donde PostgreSQL puede ser el límite: medir aparte la lectura y la decodificación pediría código nuevo, y el informe lo dice. Los números entran como son, aunque Rattle pierda.
  - **Uno a la vez, en el mini PC:** cada consumer corre solo, en su contenedor con 2 CPU y como máximo 16 GiB de memoria. El tópico se llena antes, y cada uno lee hasta el final. Lo que corre todo también mantiene despierta la computadora hasta el final.
  - **Tres ciclos, en un solo PostgreSQL y un solo Kafka, desde el 29/12/2026:** un ciclo es una ejecución de cada programa. Hay una sola base de datos, con un esquema para cada ejecución: `go_1`, `python_1`, `rattle_1` y así, nueve en total, para que el SQL pueda comparar sus filas. PostgreSQL se reinicia antes de cada ejecución, para que nadie encuentre la memoria llena con el trabajo del anterior. En los dos ensayos, el primero en ejecutarse en un PostgreSQL nuevo escribió el doble en el disco ([diario](journal/phase-6.es-419.md#el-ensayo-la-carga)). Aquí solo `go_1` corre en uno nuevo, y el informe lo dice al lado de sus números.
  - **Un usuario para los consumers, y el administrador,** cada uno con su contraseña, en `.env`. Los tres usan `tremor_consumer`, como en la Fase 5, así que los programas no cambian. Solo uno corre a la vez, y el `search_path` del usuario tiene solo el esquema de esa ejecución. Los consumers no usan el administrador, que crea los usuarios y los esquemas, dice qué esquema usa cada ejecución, hace la limpieza que PostgreSQL todavía tiene pendiente entre dos ejecuciones, y revisa los datos de las nueve al final. Las migrations crean las tablas, como `tremor_owner`.
  - **Cada imagen corre tres veces,** una en cada ciclo, con el orden cambiado, porque la máquina se calienta: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. No hay una ejecución antes de ellas solo para calentar. Los tiempos se comparan dentro de cada ciclo, y las tablas de las otras ocho ejecuciones con las de `go_1`, fila por fila. El informe muestra los tres números de cada una, y no solo el promedio.
  - **Igual para todos:** el SQL, los límites de los lotes, la validación, lo que queda en las tablas, las tablas vacías al inicio, y CPU fijas, separadas de las de Kafka y PostgreSQL. Los contenedores usan la red de la máquina, porque el cliente en Rattle solo se conecta a 127.0.0.1.
  - **El mismo SQL, desde el 26/12/2026.** Cada consumer escribió primero el suyo, a partir de las mismas decisiones y sin leer los otros, para que un error no estuviera en todos. Las tablas quedaron iguales, y el comando de los ID tenía tres textos con tres velocidades. En la nube, con el mismo cliente, 200.000 filas y 9 rondas de 1.000 eventos, la mediana fue de 317 ms con el texto de Rattle, 427 con el de Go y 563 con el de Python. De aquí en adelante, todos usan el de Rattle, para que la comparación sea de los programas. Los otros comandos hacen lo mismo. Solo Rattle convierte los enteros en decimales dentro del SQL, y el informe lo dice.
  - **Lotes casi iguales:** como máximo 1.000 mensajes en cada transacción. El consumer en Go también termina un lote donde termina una respuesta de Kafka, y el de Python no. Con 60.000 mensajes, fueron 61 transacciones contra 60, en una ejecución de cada uno. El informe dice cuántas hizo cada uno.
  - **El mismo cuidado en el código:** Go y Python siguen las reglas de este repositorio, cada uno con sus bibliotecas: un comentario de documentación en cada archivo, tipo y función, funciones cortas, una revisión automática del código, pruebas y versiones exactas. Así, la comparación es entre tres programas escritos con el mismo cuidado.
  - **Lo que se mide:** mensajes guardados por segundo, tiempo de CPU por millón de mensajes, el pico de memoria, y los bytes escritos en el disco y el espacio que ocupan las tablas. El tiempo de cada lote y el tiempo total salen del registro.
  - **La comparación y sus informes son en Python:** lee el esquema de cada ejecución, como administrador, para los mensajes, y Docker, durante la ejecución, para memoria, disco y CPU. Mide cada consumer aparte de PostgreSQL y guarda los números en bruto.
  - **Un registro en los tres,** en el mismo formato: una línea por cada lote guardado, con la hora, cuántos mensajes y cuánto tardó, y nada más, para que el registro no pese en la ejecución. El responsable del proyecto puede seguirlo en la pantalla, de la misma manera en las nueve ejecuciones, y Docker no puede descartar sus primeras líneas. El informe compara su conteo con el de PostgreSQL. Los nueve registros quedan guardados completos, con los números en bruto, en `measurements/phase-7/`.
  - **Los servidores MCP también,** después de las nueve ejecuciones, con los esquemas todavía ahí. Primero sin IA: un script les pide lo mismo a los tres servidores, en el mismo esquema, y las respuestas tienen que ser iguales, e iguales a las de una consulta SQL. Las preguntas a un asistente de IA son las del [ensayo de la Fase 6](journal/phase-6.es-419.md#el-ensayo-con-un-asistente-de-ia), que el informe muestra como ejemplo, y no como comparación: los servidores le dieron los mismos bytes, así que preguntar de nuevo mediría el modelo. Se hacen de nuevo solo si cambia un servidor o la descripción de una tool: cuál fue el mayor terremoto de la semana, cuántos hubo ayer, si uno de ellos cambió de magnitud. Y algunas preguntas equivocadas a propósito, como un terremoto que no existe, o un pedido de borrar la tabla: el servidor tiene que responder con un error claro o una lista vacía, y no cambiar nada.
  - **Cualquiera puede repetirla:** las tres imágenes se publican en el registro de GitHub, con una etiqueta fija, y el informe trae sus digests. La de Rattle lleva el programa ya compilado, así que nadie tiene que compilar el compilador. El repositorio tiene el `Dockerfile` de cada una y lo que llena el tópico, y el informe trae el programa corto que hace las nueve ejecuciones con `scripts/rehearse.py`, sin cambiarlo. Las imágenes son para x86-64, y otra máquina da otros números. El catálogo se tiene que descargar de nuevo, y el USGS lo revisa, así que la carga no es idéntica.
  - **Dicho en el informe:** qué biblioteca usa cada uno. La de Kafka para Python está escrita en C por debajo.
  - **El precio de las pruebas formales:** cuánto tiempo llevó escribir cada consumer, con sus tests, y cuántos defectos encontró cada capa. Los tiempos de Rattle están en los diarios, y los de Go y de Python se anotan mientras se hacen. Un asistente de IA escribe los tres, en las mismas semanas, con las decisiones ya tomadas y con los clientes de Kafka y de PostgreSQL en Rattle ya listos. El informe lo dice, y cuenta aparte el tiempo de esos clientes.
  - **La elección de Go y Python:** son lo que el responsable del proyecto usaría para entregar un servicio como este. Rust y Java también sirven para eso, y quedaron afuera para que la comparación quepa en una persona y un mini PC. Es una elección, y no dice nada sobre esos lenguajes.
  - **Las predicciones, escritas el 25/12/2026, antes de cualquier ejecución.** El responsable del proyecto: Rattle le gana a Go, porque sus bibliotecas están hechas para este proyecto y compiladas junto con el programa. El asistente de IA: Go y Rattle cerca uno del otro, y Python atrás, pero no lejos, porque PostgreSQL puede ser el límite. Si Rattle gana, el informe dice que el motivo puede ser la biblioteca hecha a medida, y no el lenguaje.
- **El lenguaje, visto desde este proyecto:** qué ayudó en Rattle, qué estorbó y qué le falta todavía, cada punto con un ejemplo de los diarios: aprender el lenguaje, escribir las pruebas formales, el tiempo de compilación, los errores del compilador, las bibliotecas que aún no existen y la velocidad.
- **Lo que hace falta para repetir esto:** las dos máquinas que compilaron el compilador en la Fase 0, al lado de lo que pide el README de Rattle. Una quedó por debajo, con un tercio de los núcleos y menos de la mitad de la memoria, y las dos llegaron al mismo compilador, byte por byte.
- **Lo que esto no es:** es un laboratorio, sin promesa de estabilidad ni de seguridad, y no es para producción. Ningún especialista en infraestructura, DevOps o seguridad lo revisó, así que nadie debe usarlo en producción sin eso. Las pruebas formales cubren lo que dicen los contratos, y no el proyecto entero.
- **Las conclusiones del responsable del proyecto,** con sus propias palabras y firmadas, están en el artículo. El asistente solo señala errores de tipeo y las traduce.
- **Un artículo, en `docs/poc-article.md`:** la historia del proyecto, para desarrolladores y para quien tenga curiosidad. El responsable del proyecto lo escribe en inglés, y el asistente ayuda a actualizarlo y a revisarlo. Las traducciones al portugués y al español solo llegan después de que el responsable aprueba el texto en inglés, en el mismo pull request, que queda abierto hasta que estén los tres. No pasa por revisión por pares, y lo dice. También dice cómo se usó la IA. Los números salen de los mismos archivos que el informe. La dedicatoria y los agradecimientos los elige el responsable, que aprueba cada palabra.

## Lo que las pruebas formales dirán y lo que no

- **Probado:** los códecs decodifican lo que codifican y nunca leen fuera de los límites, un CRC incorrecto siempre se rechaza, todo evento enviado a PostgreSQL está dentro de los límites, y la sesión nunca envía `COMMIT` antes del update del offset de la misma transacción.
- **Supuesto:** que Kafka y PostgreSQL se comportan como dice su documentación, los modelos de Linux y de x86, AnTT y el front-end de Rattle. Así que "exactamente una vez" es una prueba sobre lo que enviamos, más una prueba de caída.
