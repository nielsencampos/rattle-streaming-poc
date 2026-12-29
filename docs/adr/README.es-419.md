# Decisiones

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español (Latinoamérica)**

Un ADR (registro de decisión de arquitectura) es una nota corta sobre una decisión: el contexto, las opciones, lo que se eligió y cuánto cuesta. Una decisión puede cambiar. En ese caso, la página anterior se queda, dice cuál la reemplazó, y la nueva recibe el número siguiente.

| | Decisión |
|---|---|
| 1 | [Llamadas al sistema directas y códecs puros](0001-raw-system-calls-and-pure-codecs.es-419.md) |
| 2 | [Una API flexible de Kafka y tres simples](0002-kafka-api-versions.es-419.md) |
| 3 | [SCRAM-SHA-256, escrito en Rattle](0003-scram-written-in-rattle.es-419.md) |
| 4 | [El protocolo extendido, sin COPY](0004-extended-protocol-without-copy.es-419.md) |
| 5 | [El offset vive junto a los datos](0005-the-offset-lives-with-the-data.es-419.md) |
| 6 | [Un evento puede cambiar de ID](0006-an-event-may-change-its-id.es-419.md) |
| 7 | [Tools de MCP elegidas, y nada de SQL libre](0007-chosen-mcp-tools-and-no-free-sql.es-419.md) |
| 8 | [Las pruebas formales corren fuera de GitHub](0008-proofs-run-outside-github.es-419.md) |
| 9 | [Un sitio hecho de los textos, donde están](0009-a-site-made-from-the-texts-where-they-are.es-419.md) |
| 10 | [Alembic, con SQL puro](0010-alembic-with-plain-sql.es-419.md) |
| 11 | [confluent-kafka para el producer](0011-confluent-kafka-for-the-producer.es-419.md) |
| 12 | [Un mensaje binario propio](0012-a-binary-message-of-our-own.es-419.md) |
| 13 | [Dos feeds: el del día y el de la semana](0013-two-feeds-the-day-and-the-week.es-419.md) |
| 14 | [Un lector que dice por qué, y varints que rechazan bits de más](0014-a-reader-that-says-why.es-419.md) |
| 15 | [El codec sigue a los lectores del propio Kafka, y se prueba con bytes de un broker real](0015-the-codec-follows-kafkas-readers.es-419.md) |
| 16 | [El codec lee todos los batches, y el cliente elige qué entregar](0016-the-codec-reads-all-the-client-chooses.es-419.md) |
| 17 | [La función dice hasta dónde guardó](0017-the-function-says-how-far-it-saved.es-419.md) |
| 18 | [El cliente avisa lo que pasa, y no escribe log](0018-the-client-reports-what-happens.es-419.md) |
| 19 | [Checkpoints que el propio Kafka espera](0019-checkpoints-that-kafka-waits-for.es-419.md) |
| 20 | [Un límite para cada respuesta, por encima de cualquier batch válido](0020-a-limit-on-each-response.es-419.md) |
| 21 | [Cuánto esperar, qué intentar de nuevo y cuándo detenerse](0021-how-long-to-wait-and-when-to-stop.es-419.md) |
| 22 | [Dónde conecta el cliente, y por dónde empieza](0022-where-the-client-connects-and-starts.es-419.md) |
| 23 | [Lo que el cliente verifica en los `records`, y lo que entrega](0023-what-the-client-checks-and-hands-over.es-419.md) |
| 24 | [Cómo salen y llegan los bytes de un mensaje](0024-how-the-bytes-of-a-message-move.es-419.md) |
| 25 | [Cómo una conexión se abre, falla y se cierra](0025-how-a-connection-opens-and-closes.es-419.md) |
| 26 | [El bucle intenta de nuevo, cuenta lo que pasa y termina](0026-the-loop-tries-again-tells-and-ends.es-419.md) |
| 27 | [Los `records` de transacciones abortadas y abiertas también vienen](0027-records-of-aborted-transactions-come-too.es-419.md) |
| 28 | [El COMMIT va solo, después de todas las respuestas](0028-commit-goes-alone.es-419.md) |
| 29 | [Un comando por fila, enviados en grupos](0029-one-command-per-row-in-groups.es-419.md) |
| 30 | [Qué errores de PostgreSQL pasan solos](0030-which-errors-of-postgresql-pass.es-419.md) |
| 31 | [Una sola biblioteca para el socket de los dos clientes](0031-one-library-for-the-socket.es-419.md) |
| 32 | [Sin contraseña en los tests, hasta SCRAM](0032-no-password-in-the-tests-until-scram.es-419.md) |
| 33 | [Un mensaje que no conocemos detiene al cliente](0033-a-message-we-do-not-know-stops-the-client.es-419.md) |
| 34 | [Solo nuestro COMMIT termina la transacción](0034-only-our-commit-ends-the-transaction.es-419.md) |
| 35 | [Una señal no interrumpe la transacción, y una pregunta es un SELECT](0035-a-signal-does-not-stop-a-save.es-419.md) |
| 36 | [Con contraseña, solo un servidor que firma](0036-only-a-server-that-signs.es-419.md) |
| 37 | [Un límite para las iteraciones, y la clave hecha una vez](0037-a-limit-on-the-iterations.es-419.md) |
| 38 | [Linux da el número aleatorio de cada inicio de sesión](0038-linux-gives-the-random-number.es-419.md) |
| 39 | [Qué se rechaza, y qué detiene al consumer](0039-what-is-refused-and-what-stops.es-419.md) |
| 40 | [Una respuesta grande se guarda en partes](0040-a-large-response-is-saved-in-parts.es-419.md) |
| 41 | [El consumer reconoce el log donde se detuvo](0041-the-consumer-recognizes-the-log.es-419.md) |
| 42 | [Después de "no se sabe", primero se lee el offset](0042-after-not-known-read-the-offset.es-419.md) |
| 43 | [Un ID viejo siempre apunta al actual](0043-an-old-id-points-to-the-current-one.es-419.md) |
| 44 | [Cuando Docker inicia el consumer otra vez](0044-when-docker-starts-it-again.es-419.md) |
| 45 | [Un evento, una línea, y una línea puede perderse](0045-one-line-that-may-be-lost.es-419.md) |
| 46 | [El primer defecto da el motivo](0046-the-first-defect-gives-the-reason.es-419.md) |
| 47 | [Una fila que ya existe lleva al consumer al offset](0047-a-row-that-is-already-there.es-419.md) |
| 48 | [Cómo ve el consumer en Python el tiempo y los errores](0048-how-python-sees-time-and-errors.es-419.md) |
| 49 | [Cómo lee Kafka el consumer en Python](0049-how-python-reads-kafka.es-419.md) |
| 50 | [La demostración es contra la forma de escribir el mensaje](0050-the-proof-is-against-how-a-message-is-written.es-419.md) |
| 51 | [Cómo ve PostgreSQL el consumer en Go](0051-how-go-sees-postgresql.es-419.md) |
| 52 | [Sin ningún broker y sin error, el cliente lo intenta de nuevo](0052-no-broker-and-no-error.es-419.md) |
| 53 | [Cómo lee Kafka el consumer en Go](0053-how-go-reads-kafka.es-419.md) |
| 54 | [Cada defecto se define solo](0054-each-defect-is-defined-alone.es-419.md) |
| 55 | [El cliente pide no leer tablas enteras, al entrar](0055-the-client-asks-not-to-read-whole-tables.es-419.md) |
| 56 | [La demostración dice qué comandos tiene una parte, y las tablas ponen a prueba el SQL](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md) |
| 57 | [La base de datos tiene un offset, y el cliente de Kafka tiene otro](0057-the-database-and-the-client-have-two-offsets.es-419.md) |
| 58 | [Un solo comando para la regla de los ID](0058-one-command-for-the-rule-of-the-ids.es-419.md) |
| 59 | [Los 8 segundos son de todo el intento](0059-the-eight-seconds-are-of-the-whole-try.es-419.md) |
| 60 | [Los dos `offsets` de una fila se siguen](0060-the-two-offsets-follow-each-other.es-419.md) |
| 61 | [Lo que el programa lleva a la parte siguiente](0061-what-the-program-carries-to-the-next-part.es-419.md) |
| 62 | [Planes generales para los consumers, para la comparación](0062-general-plans-for-the-consumers.es-419.md) |
| 63 | [Una imagen con el compilador, para repetir las pruebas formales](0063-an-image-with-the-compiler.es-419.md) |
| 64 | [PostgreSQL escribe la respuesta](0064-postgresql-writes-the-answer.es-419.md) |
| 65 | [Cada servidor verifica los valores, y los decimales son textos](0065-each-server-checks-the-values.es-419.md) |
| 66 | [Una pregunta se repite una vez](0066-a-question-is-repeated-once.es-419.md) |
| 67 | [Una conexión tiene varias preguntas, elegidas por su nombre](0067-many-questions-by-their-names.es-419.md) |
| 68 | [Rattle lee JSON sin límite de profundidad](0068-json-has-no-limit-of-depth.es-419.md) |
| 69 | [El JSON se escribe a partir de valores siempre buenos](0069-json-is-written-from-values.es-419.md) |
| 70 | [Qué error de MCP viene primero, en Rattle](0070-which-error-comes-first.es-419.md) |
| 71 | [Las respuestas de MCP se especifican por lo que encuentra quien lee](0071-an-answer-is-what-a-reader-finds.es-419.md) |
| 72 | [Cuándo sale el servidor MCP en Rattle](0072-when-the-mcp-server-in-rattle-leaves.es-419.md) |
| 73 | [Nada de lo que corre cambia en la Fase 7](0073-nothing-that-runs-changes.es-419.md) |
