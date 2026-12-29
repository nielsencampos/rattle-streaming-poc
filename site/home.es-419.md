# ¿Se puede confiar en el código que escribe una IA?

[English](home.md) · [Português (Brasil)](home.pt-BR.md) · **Español (Latinoamérica)**

Un laboratorio para averiguarlo, todavía en construcción: un flujo real de terremotos y programas que llevan una prueba formal de lo que hacen.

- [Leer el diario](../docs/journal/phase-0.es-419.md)
- [Por qué este proyecto](../docs/why.es-419.md)
- [Kafka en un disco de vinilo](../docs/kafka-on-vinyl.es-419.md), para quien nunca trabajó en TI

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

## El diario

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo tomó.

- [Fase 0](../docs/journal/phase-0.es-419.md): Rattle compilado desde el código en dos máquinas, en 3 h 42 min en un mini PC con un ventilador de mesa, y la primera prueba formal.
- [Fase 1](../docs/journal/phase-1.es-419.md): Kafka, PostgreSQL y el producer que lee los terremotos.
- [Fase 2](../docs/journal/phase-2.es-419.md): los mensajes de Kafka, con prueba formal en Rattle y tests con un broker real, y los dos puntos ciegos de las pruebas formales que encontró la revisión.
- [Fase 3](../docs/journal/phase-3.es-419.md): el cliente de Kafka, con prueba formal en Rattle y tests con un Kafka real que se detiene, muere y vuelve, lo que la revisión logró que la prueba aceptara, y el defecto que los tests encontraron en nuestro producer.
- [Fase 4](../docs/journal/phase-4.es-419.md): el cliente de PostgreSQL, demostrado en Rattle, la entrada con contraseña, solo en un servidor que firma, las muertes en medio de lotes con un PostgreSQL real, y qué hacer cuando nadie sabe si un lote se guardó.
- [Fase 5](../docs/journal/phase-5.es-419.md): el consumer de terremotos, en Rattle, con el camino del offset probado, y otros dos, en Python y en Go, para verificarlo. Los tres leyeron los 4.937.093 eventos del catálogo completo del USGS y dejaron las mismas tablas, sin perder ni repetir ninguno. Sus [imágenes](../docs/consumer.es-419.md#en-un-contenedor) son públicas.
- [Fase 6](../docs/journal/phase-6.es-419.md): los servidores MCP, en Rattle, Go y Python. Los tres dan las mismas respuestas, y correctas, con el catálogo completo del USGS, y un asistente de IA los usó. Sus [imágenes](../docs/mcp.es-419.md#iniciarlo-en-un-contenedor) son públicas.
- [Fase 7](../docs/journal/phase-7.es-419.md), en curso: el sitio, notas para el informe, y nueve ejecuciones con el catálogo completo. Los tres consumers dejaron las mismas tablas, y Rattle fue el más lento y el más ligero en memoria. El [informe final](../docs/poc-report.es-419.md) lo tiene todo.

## Qué es

El USGS publica los terremotos de todo el mundo. Un producer, en Python, los lee y los envía a Kafka. Un consumer revisa cada uno y lo guarda en PostgreSQL. Ese consumer y sus clientes de Kafka y PostgreSQL están escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable.

## En qué punto está

Las Fases 0 a 6 están listas, y el [plan](../docs/plan.es-419.md) las describe todas. La Fase 7, la última, está en curso: las mediciones y el informe están listos, y falta un artículo.

| Fase | Qué trae | Situación |
|---|---|---|
| 0 | Rattle compilado y el primer programa probado | Lista |
| 1 | Kafka, PostgreSQL, el mensaje y el producer | Lista |
| 2 | Los mensajes de Kafka, en Rattle | Lista |
| 3 | Cliente de Kafka, en Rattle | Lista |
| 4 | Cliente de PostgreSQL, en Rattle | Lista |
| 5 | Consumer de terremotos, en Rattle, verificado por otros en Python y en Go | Lista |
| 6 | Servidores MCP, para preguntar sobre los terremotos, en Rattle, Go y Python | Lista |
| 7 | Mediciones, informe, artículo y revisión final | En curso |

## Qué está probado y qué no

**Con prueba formal:** un programa pequeño, [`rattle/here`](../rattle/here/src/main.rt), que abre una conexión TCP, envía un saludo y lee la respuesta.

- Hace como máximo cuatro llamadas al sistema, en orden, y nada más. Nunca entra en pánico.
- Si su código de salida es 0, la respuesta fue el mismo saludo.

**Con prueba formal:** los mensajes de Kafka que usa el cliente, en [`rattle/tremor_kafka`](../rattle/tremor_kafka): ApiVersions v3, Metadata v4, ListOffsets v1 y Fetch v4, con los record batches v2 y su CRC32C.

- Decodificar da exactamente lo que da la especificación, para cualesquiera bytes, con un error que dice qué campo, en qué byte. Nunca entra en pánico ni lee más allá del fin.
- Una cuenta mayor que los bytes que quedan se rechaza, y un batch con el CRC32C equivocado siempre se rechaza.
- Decodificar lo que se codificó devuelve el mismo valor.

**Con prueba formal:** el cliente de Kafka, en [`rattle/tremor_kafka/client`](../rattle/tremor_kafka/client), que lee una partición y le da los `records` a una función que los guarda.

- Cada llamada tiene exactamente los `records` que daría una respuesta bien formada desde ese offset, en orden. Ninguno se salta entre lo guardado y el próximo pedido.
- El offset que devuelve es aquel hasta donde la función dijo que guardó. Nunca entra en pánico.

**Con prueba formal:** el cliente de PostgreSQL, en [`rattle/tremor_pg`](../rattle/tremor_pg), que guarda un lote y su offset en una sola transacción, sea cual sea la respuesta del servidor y donde sea que se corte la conexión.

- El `COMMIT` va solo y como máximo una vez, solo después de que cada comando fue respondido, sin error y con el número de filas que tenía que cambiar.
- Solo dice "guardado" si PostgreSQL respondió `COMMIT`. Si nadie puede saberlo, lo dice, y nunca "guardado" ni "no guardado". Nunca entra en pánico.
- Con una contraseña, ningún comando va al servidor antes de la firma correcta de este. Que nadie haga esa firma sin saber la contraseña es una suposición, y no está probado.

**Con prueba formal:** el camino del offset en el consumer, en [`rattle/consumer`](../rattle/consumer).

- Solo una respuesta de PostgreSQL cambia el offset, o la cuenta de lo que está guardado, y el cliente de Kafka oye ese número, y ningún otro.
- Cada intento recibe los próximos `records`, en orden, y el offset que dejó el intento anterior.

**Con prueba formal:** lo que pregunta el servidor MCP, en [`rattle/mcp`](../rattle/mcp), sea lo que sea que mande el asistente. Tiene su propio lector y escritor de JSON, en [`rattle/json`](../rattle/json).

- Lo que va a PostgreSQL es una de ocho preguntas escritas en el programa, todas empiezan con `SELECT`, y solo por una llamada buena de una herramienta que existe. Los valores van separados del SQL.
- Las respuestas salen en el orden de los pedidos, y el texto de una respuesta buena es el que dio PostgreSQL, byte por byte. Nunca entra en pánico.

**Con tests, pero sin prueba formal:**

- Que esas respuestas son las que mandó Kafka. Un Kafka real se detuvo, se mató y se limitó, y el cliente se mató 689 veces en una ejecución: nada se perdió, se repitió ni salió de orden.
- Que PostgreSQL conserva lo que confirmó y deshace una transacción cuya conexión se cerró antes del `COMMIT`. En una ejecución con uno real, al cliente se lo mató o se le avisó que saliera más de 600 veces, y el servidor se cayó 12 veces: nada se perdió ni se repitió.
- El resto del consumer: el SQL, el log, las esperas, y lo que pasa cuando se lo mata, o cuando sus servidores se matan, se detienen o se congelan. Otros dos consumers, en Python y en Go, dejan las mismas tablas, también con el catálogo completo del USGS.
- El resto del servidor MCP: que su SQL pregunta lo correcto, los tiempos, el log y cómo termina. Otros dos, en Python y en Go, dan las mismas respuestas.
- El producer, que está en Python. Su primera ejecución real publicó 1.812 terremotos en Kafka.
- Que un decodificador mantiene la misma pila y no reserva memoria antes de sus revisiones, con cuantos elementos sean. Tests con un millón de elementos lo muestran, y el código usa bucles, sin recursión.
- Qué quieren decir los valores de Kafka, como un offset −1 con error. Las especificaciones dicen qué bytes vienen, no qué quiere decir Kafka con ellos.

**Sin prueba formal:**

- Lo que el cliente de Kafka no puede ver: si el tópico se hace de nuevo, o si Kafka pierde el final del log, y el log después crece más allá del offset guardado, [se pierden `records` sin aviso](../docs/adr/0022-where-the-client-connects-and-starts.es-419.md).
- El compilador. El que se compiló aquí viene sin una prueba sobre sí mismo, y confiamos en él.
- El mundo de afuera: la red, Kafka y PostgreSQL. Una prueba cubre lo que nuestro código hace con lo que ellos responden.

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](../docs/adr/0008-proofs-run-outside-github.es-419.md).

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está en [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), bajo la [licencia MIT](../LICENSE), y el [README](../README.es-419.md) dice cómo correrlo.
