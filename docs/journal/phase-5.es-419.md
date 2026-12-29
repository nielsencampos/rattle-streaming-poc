# Diario de la Fase 5: el consumer

[English](phase-5.md) · [Português (Brasil)](phase-5.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

25/12/2026. Esta parte no se hizo en el mini PC del responsable del proyecto, sino en un contenedor en la nube con 4 núcleos y 15 GiB. Tiene Docker y no tiene el compilador de Rattle, así que nada de esto se demostró. Programas en Python le hicieron preguntas a un PostgreSQL 19.0 real y a Docker 29.10.2. Cada caso se ejecutó una vez, salvo donde el texto dice más.

**Lo que sorprendió:**

- **Un mensaje válido podía detener al consumer para siempre.** El formato permite un ID de hasta 32.767 bytes, y PostgreSQL rechaza uno de 2.800 en el índice. También rechaza horas extremas. Es la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md).
- **Un lote grande podía no guardarse nunca.** 10.000 eventos en una transacción tardaron 10,02 s, por encima de cualquier límite que `docker stop` permite. Es la [decisión 40](../adr/0040-a-large-response-is-saved-in-parts.es-419.md).
- **Faltaba un índice.** Sin él, cada 1.000 eventos tardaban más que los 1.000 anteriores. Eso y un ID que vuelve solo son la [decisión 43](../adr/0043-an-old-id-points-to-the-current-one.es-419.md).

**La regla de los ID** se comparó con un modelo de unas 10 líneas, en 150 historias aleatorias. Ninguna fue diferente.

**Lo que salió mal:** el asistente le dijo al responsable del proyecto, de memoria, que `on-failure` no inicia un programa otra vez después de que el propio Docker se reinicia. La prueba mostró que sí. Está en la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md).

**La cuestión de `libpq`.** La Fase 4 vio que entra en un servidor que no firma. Antes de que eso vaya al informe, el responsable del proyecto pidió verificar si hay que avisar a PostgreSQL. No hace falta: el código de `libpq` ya lo describe, y hay una opción que rechaza un servidor así. La [decisión 36](../adr/0036-only-a-server-that-signs.es-419.md) ahora lo dice.

| El servidor falso | `libpq` 18.7, por defecto | Con `require_auth=scram-sha-256` |
|---|---|---|
| Pide SCRAM, y omite la firma | Entra | Rechaza |
| Envía una firma incorrecta | Rechaza | Rechaza |
| No pide nada | Entra | Rechaza |

**No se intentó:** una computadora que se reinicia de verdad, la velocidad del programa en Rattle, y con qué frecuencia el USGS envía un ID sin los otros.

**Lo que encontró la revisión.** El primer texto de la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) detendría el servicio del todo después de un reinicio en un mal momento, sin nadie más moviendo el offset. Se corrigió antes del pull request.

El responsable del proyecto aprobó las decisiones, que son los ADR 39 a 44.

## Pull request 2: la migration

25/12/2026, en el mismo tipo de contenedor en la nube. La migration 0004 agrega las horas de llegada, el último registro de cada partición y el índice de los ID reemplazados. Los permisos no cambiaron: valen para tablas enteras.

**La hora y la clave del último registro no son lo que parecen.** La primera idea es un `timestamptz` y un `text`. Pero el consumer también pasa por los registros que rechaza, y la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md) rechaza, entre otros, una hora fuera del límite y una clave que no es el ID. Esas columnas no aceptarían algunos de ellos, y el consumer se detendría en un registro que debía rechazar. Por eso, la hora es un `bigint` en milisegundos y la clave es un `bytea`. Una prueba guarda el mayor y el menor número de 64 bits, y una clave que no es UTF-8. El responsable del proyecto eligió los nombres.

**La regla de los ID** ahora es una prueba: 150 historias aleatorias, con semillas fijas, comparadas con el modelo después de cada mensaje, y no solo al final. La regla se rompió a propósito de cinco maneras, una a la vez:

| Lo que se cambió | Historias que fallaron |
|---|---|
| Gana la versión más antigua | 143 |
| No se siguen los punteros | 126 |
| Las filas que apuntan a un ID quedan afuera | 58 |
| Ninguna regla para el empate | 34 |
| Los ID siguen el orden de un idioma, `en-x-icu`, y no byte por byte | 45 |

**Lo que la prueba no puede ver aquí:** quitar `COLLATE "C"` no cambió nada. La imagen de PostgreSQL es Alpine, cuyo orden es byte por byte incluso con `en_US.utf8`. La regla lo mantiene, ya que otra imagen puede tener otro orden.

**El modelo de datos** se releyó contra los ADR 39 a 44. Todavía decía que un ID antiguo puede apuntar a una fila que aún no existe, y la decisión 43 ya no lo permite.

## Los consumers en Python y en Go vienen antes

25/12/2026. El responsable del proyecto sugirió hacerlos en esta fase, al lado del de Rattle, como una verificación más. El [plan](../plan.es-419.md#tres-consumers-que-se-verifican) dice cómo.

**Lo que esto mostró antes de cualquier código:** la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md) dice que el motivo de un rechazo es uno de una lista fija, y ningún texto tenía esa lista, ni cuál motivo vale cuando un mensaje tiene dos defectos. Con un solo consumer, nadie lo notaría.

El plan también recibió las columnas y el índice de la migration 0004.

El 26/12/2026, el responsable del proyecto pidió un paso más al final de esta fase: un [ensayo de la Fase 7](../plan.es-419.md#un-ensayo-de-la-fase-7), con una ejecución de cada consumer, para que nada grande tenga que cambiar allá. Con solo escribirlo, ya apareció una cosa: el plan de la Fase 7 tenía un usuario de PostgreSQL para cada consumer, y los textos de esta fase les dan el mismo a todos. El responsable del proyecto eligió un solo usuario. Los registros de las ejecuciones también quedan guardados en el repositorio, aquí y en la Fase 7.

## Pull request 3: las líneas de log

25/12/2026, en el mini PC, con el compilador. `rattle/log` arma una línea y se la entrega a Linux, o la pierde. La [decisión 45](../adr/0045-one-line-that-may-be-lost.es-419.md) tiene el formato y los motivos. Quien mantiene el proyecto aprobó la especificación antes de cualquier código, con el corte en 512 bytes en lugar de 1.000, para que la línea más larga pase de 4.037 a 2.085 bytes, muy por debajo de los 4.096 que Linux escribe en un pipe de una vez.

**Lo que está demostrado:** sea cual sea el texto, el único salto de línea es el último byte y el resto es ASCII visible; la línea es exactamente la de la definición, con 2.085 bytes como máximo; la fecha existe en el calendario y es la de ese milisegundo; y `write` hace solo sus tres llamadas, en orden, y nunca entra en pánico.

**Lo que solo está puesto a prueba,** por `scripts/check_log.py`, en 14 casos que corren al mismo tiempo, en menos de un segundo: un pipe lleno, uno que se llena, uno que nadie lee, un archivo, un disco sin espacio, ninguna salida de errores, las llamadas que ve `strace`, y la hora contra la de Python.

**Lo que se trabó:**

- **La fecha era un árbol de 8.029 años.** La definición quita un año a la vez, y el verificador la abría entera. La definición ahora queda cerrada, y las demostraciones hablan del año, del mes y del día encontrados.
- **El primer experimento sin salida de errores estaba mal.** `strace` le da una al programa que inicia. El experimento se hizo de nuevo sin él.
- **`strace` no ve el reloj,** que Linux responde sin una llamada al sistema. Entonces un reloj que falla está demostrado, pero no puesto a prueba.

**Roturas a propósito.** 22 cambios solo en el programa: la demostración rechazó todos. Después, 9 con el mismo error en el programa y en la definición, lo que una demostración muchas veces no puede ver:

| El mismo error en los dos | Quién lo rechazó |
|---|---|
| Años bisiestos solo por el 4 | La demostración |
| El byte DEL va como es | La demostración |
| Un salto de línea va como es | La demostración |
| Hexadecimal con letras mayúsculas | Los ejemplos y `check_log.py` |
| La barra invertida va como es | Los ejemplos y `check_log.py` |
| `WARN` en lugar de `WARNING` | Los ejemplos y `check_log.py` |
| Espera 1 segundo por espacio | Solo `check_log.py` |
| Otro reloj | Solo `check_log.py` |
| La salida estándar | Solo `check_log.py` |

Las tres últimas necesitan `check_log.py`, que no corre en el CI, porque el CI no tiene el compilador.

**Lo que encontró la revisión:** la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md) le deja el motivo de una parada a la última línea del log, y esa línea también puede perderse. La decisión 45 ahora lo dice.

**Tiempo:** cerca de 20 minutos desde el primer archivo hasta la revisión, con unos 18 intentos de la demostración. La especificación y los experimentos anteriores no se cronometraron.

## El consumer en Python: los motivos, y el tópico de las pruebas

25/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB, con Docker y sin el compilador de Rattle. El asistente leyó solo los textos, y nada del código del consumer en Rattle. Antes de cualquier código del consumer, programas desechables le preguntaron a un Kafka 4.4.0 y a un PostgreSQL 19.0 reales.

**Lo que tres sesiones encontraron al leer los mismos textos,** antes de cualquier código de un consumer. La idea de adelantar Go y Python fue del responsable del proyecto.

- **Una versión desconocida con otro defecto: ¿detenerse o rechazar?** La sesión del consumer en Go hizo esta pregunta y cinco más que la lista de motivos tenía que responder. Esta era la más seria: dos programas podían detenerse en un offset diferente cada uno, los dos siguiendo los textos. Esta sesión llegó a los mismos vacíos, y la [decisión 46](../adr/0046-the-first-defect-gives-the-reason.es-419.md) los cierra. `testdata/records-v1.json` tiene 92 `records` y las tablas que tienen que dejar.
- **Un reinicio en un mal momento podía detener el servicio.** Esta sesión vio que el segundo intento de una parte con un record rechazado da `23505`, y un PostgreSQL real lo mostró. Un consumer en Rattle que siguiera los textos también se detendría. El error estaba en las decisiones 41 y 42, que el asistente escribió y revisó antes del pull request, y la revisión no lo vio.
- **Lo mismo en la primera fila de `consumer_offsets`.** La sesión de planificación lo sospechó al leer la propuesta de esta, y PostgreSQL también lo mostró. Los dos casos son la [decisión 47](../adr/0047-a-row-that-is-already-there.es-419.md).
- **El nombre del tópico no podía cambiar.** La decisión 41 dice que hay que darle otro nombre al tópico, y el producer lo tiene fijo en el código. Pasa a ser una configuración junto con el programa.

**El límite de esto:** salió de la lectura de los textos y de pruebas con servidores reales, y no de comparar programas, que todavía no existen. El mismo asistente trabaja en las tres sesiones.

**Cómo se verificó el archivo.** Un programa desechable hizo las tablas con un modelo simple. Otro guardó los `records` buenos en un PostgreSQL real, con la regla de los ID de las pruebas de las migrations, y `earthquakes` y `earthquake_revisions` salieron iguales. Los `records` fueron a un Kafka real y volvieron iguales, con las claves y los valores nulos, los vacíos, y los que no tienen hora. Kafka rechaza una hora posterior al año 9999, a menos que el tópico lo permita, y acepta una anterior al año 1.

**Lo que quedó sin explicación:** la primera vez que `librdkafka` leyó esos `records`, no llegó nada durante 10 segundos, y el programa se rindió. En más de 130 lecturas después de esa, con cerca de 30 Kafka nuevos, no volvió a pasar. No se conoce la causa.

**La primera versión del archivo dejaba pasar un orden equivocado.** Un validador desechable siguió la lista, y después la lista se cambió a propósito, con un motivo movido antes de otro. Solo con pares de vecinos, 24 órdenes equivocados daban los mismos motivos. Ahora cada motivo también aparece con todo lo que viene después mal, y solo no se ven los cinco pares que nunca pueden venir juntos, como sin profundidad y profundidad fuera del límite.

**Todavía sin probar:** un consumer real, ya que no existe ninguno.

**Tiempo:** unos 7 minutos para leer, experimentar y proponer, y 15 para esta parte, sin la espera por las respuestas del responsable del proyecto.

### Las verificaciones de un record

25/12/2026. Una función sin IO, en `tremor_consumer/validate.py`, da el evento o el primer motivo de la lista. Usa el decoder del producer, que ya rechazaba todo lo que dice la página. Los 92 `records` y las otras 4 paradas dieron lo que espera el archivo, en la primera ejecución.

**¿El archivo puede ver un error?** Cada límite se movió en uno, hacia cada lado, uno a la vez: 22 cambios, y los ejemplos fallaron en todos. Después, 300.000 mensajes, hechos al cambiar bytes de los ejemplos al azar, dieron un motivo, un evento o una parada, y nunca otro error.

**Tiempo:** unos 3 minutos para el código y sus pruebas.

### Guardar en PostgreSQL

25/12/2026. El archivo `tremor_consumer/store.py` guarda los `records` en partes, según las reglas de las decisiones 5, 41, 42, 43 y 47. La [decisión 48](../adr/0048-how-python-sees-time-and-errors.es-419.md) dice en qué difiere Python de Rattle. Las tablas de los ejemplos salieron como se esperaba, en partes de 1, 7 y 1.000 `records`.

**El `COMMIT` que nadie oyó** se hizo de verdad: PostgreSQL esperó a un segundo servidor que no existe, el tiempo se acabó, y el siguiente intento llegó con la primera transacción todavía abierta. Con y sin `records` rechazados, en la primera parte y en una posterior, nada se guardó dos veces, y no hubo `23505`.

**Los ejemplos compartidos tenían dos huecos.** El código se rompió a propósito, un lugar a la vez, 17 veces. Sin la regla de que una versión más vieja no reemplaza a una más nueva, ninguna tabla cambió: un record posterior escondía el error. Lo mismo pasó con un consumer que olvida los ID que apuntaban a uno reemplazado. `testdata/records-v1.json` ahora tiene 4 `records` más, 96 en total, y cada offset después del 20 cambió. Un consumer en Go o Rattle con esos errores también habría pasado.

**Un hueco estaba en las pruebas de esta parte:** un rechazo que ya existía debía olvidarse después de leer el offset, y nada fallaba sin eso. Ahora una prueba falla. Una de las 17 roturas, una conexión que nunca se cierra, no dio un fallo: las pruebas se quedaron quietas, a la espera de las tablas que retenía.

**Una prueba que falló 2 veces de 12.** PostgreSQL empieza a esperar al segundo servidor un tiempo después de leer la configuración, así que algún `COMMIT` no esperaba. La prueba ahora aguarda hasta que uno espere. Después de eso, pasó 12 veces de 12.

**Lo que casi fue al log:** el error de PostgreSQL para una fila rechazada tiene la fila entera en el detalle. Ahora solo sale el mensaje principal.

**Todavía sin probar:** PostgreSQL detenido o muerto en medio de una parte, y Kafka. Los dos vienen con el programa.

**Tiempo:** unos 20 minutos, con las roturas y los textos.

### El programa

25 y 26/12/2026. El comando `consume` lee Kafka y guarda en PostgreSQL. La [decisión 49](../adr/0049-how-python-reads-kafka.es-419.md) dice cómo usa `librdkafka`, y [la página del consumer](../consumer.es-419.md) tiene la configuración y las frases del log, para los tres consumers. El mantenedor pidió esa lista, la prueba de una transacción cancelada y una línea propia para las líneas perdidas.

**Con el feed real:** el producer envió los 1.854 eventos de una semana, y el consumer guardó todos en dos partes, de 510 y 540 ms. Ninguno fue rechazado.

**Puesto a prueba con Kafka y PostgreSQL reales:** los ejemplos compartidos de punta a punta, una transacción cancelada, un consumer muerto varias veces en 8.000 `records`, cada servidor detenido y muerto en medio del trabajo, una señal en tres momentos, otro log con el mismo nombre y un tópico que no existe o que llega tarde. Con `read_committed` en lugar de nuestra configuración, la prueba de la transacción cancelada falla, como debe.

**Lo que solo apareció al mirar el log real.** Las pruebas pasaban, y una caída corta de Kafka había llenado el log con más de 100 líneas iguales. Y una pregunta a Kafka esperaba detrás de una lectura que él retenía, así que un Kafka sano parecía lento. Ahora cada tipo de error sale una vez en una caída, y la pregunta tiene una conexión propia.

**Una lectura que nunca volvió.** Después de una caída de Kafka, `librdkafka` no leyó otra vez, con Kafka de vuelta y un record a la espera. Parece ser el defecto que la [decisión 11](../adr/0011-confluent-kafka-for-the-producer.es-419.md) encontró en el producer. El consumer ya tenía la verificación que encuentra eso. Cambió el cliente 28 segundos después del comienzo de la caída, y siguió.

**La primera ejecución del CI falló,** en la preparación de 2 de las 34 pruebas, con el error `_DESTROY_BROKER` de `librdkafka`. La sesión de planificación lo midió, y las evidencias están en la [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70). El mismo error tiene dos casos aquí. En las pruebas, el cliente que crea los tópicos intentaba `localhost`, que puede tener dos direcciones: ahora usa solo IPv4, como los programas. En el programa, un Kafka que muere podía dar el mismo error a la pregunta de dónde termina el log, y el consumer se detenía del todo. Ahora sigue ([decisión 49](../adr/0049-how-python-reads-kafka.es-419.md)). Una prueba le da ese error, y falla sin el cambio. En el código de la biblioteca, ningún otro error propio de ella que llega al consumer en una caída faltaba en la lista.

**Un límite demasiado corto** nunca dejaba terminar la lectura: con menos que los 5 segundos en que Kafka puede retenerla, la verificación la empezaba otra vez sin fin. Una prueba lo mostró. El límite ahora es de 30 segundos.

**Ningún `traceback`.** El mantenedor vio que un error guarda el que lo causó, con la fila entera de PostgreSQL. Solo el mensaje del error va al log, y un error que nadie esperaba da solo su tipo y su lugar.

**Sin probar:** una cuota, un CRC incorrecto, Docker iniciando el programa otra vez y un corte de energía. Todavía no hay una imagen de este programa.

**Tiempo:** unos 35 minutos, con las pruebas y los textos.

## El consumer en Go: las verificaciones y las líneas de log

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB, con Docker y sin el compilador de Rattle. El asistente leyó los textos, y nada del código de los consumers en Rattle y en Python. Esta misma página le contó que el de Python usa el decoder del producer, así que tampoco leyó ese código. La regla de los ID en SQL, que está en las pruebas de las migrations, también quedó sin leer.

**Lo que existe:** `go/internal/event`, una función sin IO que da el evento, un motivo o una parada, con un decoder propio; y `go/internal/logline`, el formateador que le da a `log/slog` el formato de la [decisión 45](../adr/0045-one-line-that-may-be-lost.es-419.md). El programa todavía no existe. Un solo comando, `scripts/check_go.sh`, verifica todo, aquí y en el CI.

**La primera ejecución** dio lo que esperan los archivos compartidos, en todos los `records`, mensajes y líneas. Lo que falló estaba en las pruebas: una contaba con la línea más larga de 2.085 bytes, y con el nivel `INFO` tiene 2.082. Algunas líneas también pasaban de 100 caracteres, y la nueva prueba de las reglas las encontró.

**Lo que Go hace por sí solo,** y el formato tiene que saber:

- **Un pipe que nadie lee termina el programa,** si escribe con `os.Stderr`: Go le da un SIGPIPE. El formateador llama a `write` directamente, y solo recibe un error. Una prueba inicia un programa con un pipe así, y sigue adelante.
- **Sin salida de errores,** Go abre `/dev/null` en su lugar antes de que empiece el programa. Así nada más recibe el número 2, pero las líneas cuentan como escritas.

**Roto a propósito:** 60 cambios, uno a la vez, como un límite movido en uno, un texto que no se mira, o `WARN` en lugar de `WARNING`. Las pruebas los vieron todos. Después, cada motivo se movió antes de otro, de 105 maneras: solo 4 no se vieron, y son pares que nunca pueden venir juntos. Y cerca de 1.900.000 mensajes cambiados al azar no dieron ningún pánico, y cada uno que se aceptó volvió igual al escribirse de nuevo.

**La revisión encontró** que un cambio en los archivos compartidos podía pasar sin que nadie lo viera. Go guarda el resultado de una prueba, y lo repite si nada cambió en `go/`. Los archivos están en `testdata/`, fuera de allí. Cuando el pull request del consumer en Python cambió `records-v1.json`, las pruebas en Go dijeron "ok" sin leer el archivo. El comando ahora siempre las ejecuta, y los nuevos `records` también pasaron.

**Una pregunta para los textos:** la decisión 45 pide decir cuántas líneas se perdieron en la próxima línea que salga, y también corta el texto en 512 bytes. Si la cuenta viene al final de un texto largo, el corte se la lleva. Esto queda por decidir con los textos de las líneas, antes del programa.

**Todavía sin probar:** Kafka y PostgreSQL, que vienen con los próximos pull requests.

**Tiempo:** unos 10 minutos para el código, sus pruebas y estos textos. Antes de eso, unos 5 minutos para leer y proponer. La espera por el responsable del proyecto no cuenta.

## La biblioteca de Kafka en Python, y qué mirar primero

26/12/2026, en la sesión de planificación, en un contenedor en la nube, con Docker. El responsable del proyecto detuvo el día aquí: algo no olía bien, y nada más entra en `main` antes de medir esto.

**El síntoma:** en el CI del [pull request 69](https://github.com/nielsencampos/rattle-streaming-poc/pull/69), el programa en Python, 2 de las 34 pruebas fallaron antes de empezar. `librdkafka`, la biblioteca en C que está debajo de `confluent-kafka`, dio el error `_DESTROY_BROKER` mientras la prueba creaba su tópico.

**No es solo en las pruebas.** La sesión de planificación detuvo o mató Kafka 6 veces, con la configuración del consumer, y el mismo error vino dos veces. El consumer lo trata como definitivo: se detiene, con código 0, y Docker no lo inicia de nuevo. Ningún dato se pierde, pero nada se lee hasta que alguien lo inicie. La revisión de la sesión de planificación había aprobado ese pull request sin ver esto.

**Un defecto conocido coincide con el CI.** Desde la 2.16.0, la versión usada aquí, un broker cuyo nombre tiene dos direcciones cuenta como caído cuando la primera falla, y la biblioteca descarta la conexión ([issue 5665](https://github.com/confluentinc/librdkafka/issues/5665)). `localhost` muchas veces es `127.0.0.1` y también `::1`, y Docker solo abre el puerto en la primera. La corrección está en las notas de la 2.17.0, que todavía no tiene versión final en PyPI.

**No explica el consumer,** que solo usa IPv4. Allí, el código de la biblioteca muestra que también descarta la conexión cuando Kafka se cae, y el pedido en curso recibe ese error. En los pedidos de administración, la propia biblioteca lo llama conexión perdida, para intentar de nuevo.

**La pista ya estaba en el diario,** y el responsable del proyecto la recordó. En la [Fase 1](phase-1.es-419.md), el CI había intentado la dirección IPv6 de `localhost`, y el producer y `show-messages` pasaron a usar solo IPv4. Las herramientas de las pruebas, escritas después, no. En la [Fase 3](phase-3.es-419.md), el producer de una prueba dejó de enviar después de una caída, porque `librdkafka` había quitado el único broker que conocía. El cliente en Rattle, probado en las mismas caídas, guardó exactamente lo que estaba en el log. No se hizo para evitar ese defecto: solo llama a `127.0.0.1`, por IPv4, así que no tiene una segunda dirección que intentar.

**Todavía no se sabe:**

- Si el defecto conocido es lo que pasó en el CI. Coincide, y nadie lo probó.
- Por qué una lectura, una vez, no volvió después de una caída, y si la [decisión 11](../adr/0011-confluent-kafka-for-the-producer.es-419.md) tiene la misma causa.
- Si importa que Kafka se anuncie como `localhost` mientras el consumer llama a `127.0.0.1`. El cliente en Rattle ignora la dirección anunciada ([decisión 22](../adr/0022-where-the-client-connects-and-starts.es-419.md)).

**El plan,** en este orden:

1. Medir, un caso a la vez: `localhost` con IPv4 e IPv6, y solo con IPv4; Kafka anunciado como `localhost` y como `127.0.0.1`; la biblioteca de hoy y la candidata de la 2.17.0, solo para comparar; y el cliente en Rattle, que no tiene `librdkafka`.
2. Decidir con los números. La apuesta de hoy: el consumer espera después de ese error, y las pruebas usan solo IPv4. La dirección anunciada solo cambia si eso ayuda, ya que las capturas de Rattle la tienen dentro.
3. Corregir el pull request 69, con una prueba que falla sin la corrección.
4. Después, el decoder en Rattle, la próxima parte en Go, y el resto. Los tres programas se comparan uno a la vez, nunca juntos.

### Esto iba a quedar oculto

El primer consejo de la sesión de planificación fue poner `_DESTROY_BROKER` en la lista de los errores que pasan, con una prueba. El CI quedaría verde, el pull request entraría en `main`, y nadie buscaría la causa. El consumer volvería por sí solo, y el defecto conocido, la relación con la Fase 3 y la lectura que nunca volvió quedarían fuera de la vista.

**El responsable del proyecto cambió el rumbo, tres veces:** dijo que algo andaba mal cuando el asistente ya se estaba despidiendo; pidió mirar IPv4 e IPv6, lo que llevó al defecto conocido; y mandó leer el diario, donde la pista estaba desde la Fase 1. El asistente tenía este diario a mano cuando revisó el pull request, y no vio la relación.

**La regla de aquí en adelante:** un error que solo aparece a veces se cierra con su causa, o con "causa desconocida" escrito en el diario. Se puede rodear, siempre que el texto diga que es un rodeo.

### Las mediciones

26/12/2026, en el mismo tipo de contenedor, con 4 núcleos. El responsable del proyecto las pidió antes de corregir nada o de contarlo a otros: al menos 1 error en 10 rondas, y la batería entera 3 veces. Todos los números, y el script más pequeño, están en la [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70), la primera de este proyecto. Sigue abierta.

**Eran tres problemas, y no uno:**

| Problema | 2.16.0, usada aquí | 2.17.0-RC2 |
|---|---|---|
| Crear un tópico, cuando `localhost` tiene dos direcciones y una rechaza | 28 errores en 1.020 | 0 en 1.020 |
| Preguntar dónde empieza y termina el log mientras se mata a Kafka | en 10 de 30 caídas | en 6 de 30 caídas |
| Un producer que nunca más se conecta, después de que Kafka dice que no tiene ningún broker | 28 de 60 | 26 de 60 |

- **El primero coincide con el CI.** Necesita las dos direcciones: con una sola, 0 en 1.020. Viene unas 3 veces en 100, así que ejecutar el CI otra vez podía dar verde por suerte.
- **El segundo puede detener el consumer.** Vino en 23 de 45 caídas con `docker kill`, y en ninguna de 45 con `docker stop`. Kafka anunciado como `127.0.0.1` también lo tuvo, en 7 de 30, así que la dirección anunciada queda como está.
- **El tercero es el de la Fase 3,** y la versión candidata no lo corrigió. Un producer nuevo siempre escribió, así que la [decisión 11](../adr/0011-confluent-kafka-for-the-producer.es-419.md) sigue siendo necesaria.

**A su propio ritmo, el consumer no se detuvo:** 8 lectores, en 10 caídas, con cada versión. Pregunta dónde empieza y termina el log pocas veces, y la prueba de arriba pregunta sin pausa. El riesgo es real, y pequeño.

**Un primer intento engañó.** Con 8 intentos de cada versión, el producer quedó mudo en 3 con la 2.16.0 y en ninguno con la candidata, y la sesión de planificación se lo dio al responsable del proyecto como buena noticia. Con 60 de cada una, no hubo diferencia.

**Todavía no se sabe:** la causa de la lectura que, una vez, no volvió. Todos los 16 consumers recibieron el nuevo record después de cada una de las 10 caídas, con las dos versiones. Y nadie confirmó que la segunda dirección del CI fue lo que falló allí: aquí se simuló con `127.0.0.2`, ya que el contenedor no tiene IPv6. El cliente en Rattle todavía no se midió.

### La segunda ronda, y la causa de uno de ellos

26/12/2026, el mismo día. Los scripts se escribieron de nuevo, completos, para que cualquiera los ejecute, y los tres problemas vinieron otra vez. Los números y los scripts están en [un comentario de la issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70#issuecomment-8094830693).

**La causa del segundo problema se conoce.** El log de la biblioteca la muestra. Kafka muere, la pregunta falla, y la biblioteca va a preguntar otra vez. Antes de eso, empieza de nuevo por sus primeras direcciones y descarta el broker que tenía la pregunta en espera. La pregunta entonces falla con `_DESTROY_BROKER`, y no lo intenta otra vez después de ese error.

**El consumer del pull request 69, antes y después de su cambio,** con 8 lectores que preguntan sin pausa, y Kafka muerto 30 veces con cada código: antes, un lector se detuvo 6 veces. Después, ninguno se detuvo, y el error vino 5 veces. Todos los lectores recibieron todos los `records` nuevos.

**El producer que queda mudo tiene dos correcciones,** todavía abiertas en la biblioteca: sus pull requests 5714 y 5715. En la misma prueba, ningún producer quedó mudo con ellas, 0 de 90 con cada una. La candidata de la 2.17.0, en las rondas entre ellas, tuvo 15 de 90. El responsable del proyecto autorizó esta prueba, ya que ejecuta código que los autores de la biblioteca todavía no aceptaron. Todo quedó en el contenedor, y no está en el proyecto.

**Una prueba que casi nunca falla dice poco.** Con la máquina libre, el nuevo script del producer mudo tuvo 1 de 30 con la 2.16.0. Con la máquina ocupada, tuvo 15 de 30. Por eso, las correcciones se probaron de las dos maneras.

## La comparación de los consumers

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. `scripts/compare_consumers.py` ejecuta los consumers uno después del otro, cada uno con un PostgreSQL vacío, y compara todo lo que dejan: todas las columnas de todas las tablas, menos las horas en que se guardó, los rechazos en el log, cuántos `records` dice que guardó, la última línea y el código de salida.

**Los tres todavía no se compararon.** Hoy solo existe el de Python. Los de Go y Rattle entran con su comando, y nada cambia en el script.

**Dos tópicos.** Uno tiene los ejemplos de `records-v1.json` antes de la versión desconocida, y después 1.854 mensajes reales. El otro es el archivo entero de los ejemplos, donde el consumer tiene que detenerse en el offset 94. Los mensajes reales son una semana del USGS, guardada en `testdata/feed-week.json`: un día tiene solo unos 235, menos que una parte de 1.000 `records` ([decisión 40](../adr/0040-a-large-response-is-saved-in-parts.es-419.md)).

**Los mensajes reales también tienen un resultado esperado.** La sesión de planificación lo pidió, ya que comparar un consumer con nadie verifica poco. El script lee cada mensaje con un pequeño decoder propio, y sigue los ID con el modelo simple que las pruebas de las migrations ya tenían. Con los ejemplos, ese modelo da exactamente las tablas del archivo.

**La primera diferencia fue un error del script.** Había juntado las filas de los ejemplos y las de la semana como si no tuvieran nada en común. Pero el primer ejemplo es un evento real, `av94561928`, y estaba en el feed de ese día. La primera llegada es la que queda, así que el consumer tenía razón.

**Roto a propósito.** Las pruebas cambian un valor, una hora en un microsegundo y el offset, y quitan y agregan una fila, en un PostgreSQL real. El script dice la tabla, la fila, la columna y los dos valores, o qué lado tiene la fila. Después, el consumer en Python se cambió de tres maneras:

| Qué se cambió | Qué vio el script |
|---|---|
| Un record desaparece de cada parte grande, y el offset sigue | Las filas que faltan, solo con los mensajes reales |
| La longitud pasa por un punto flotante de 32 bits | 1.248 diferencias |
| Una versión repetida cambia su fila | PostgreSQL no lo permite, y el consumer se detuvo antes del final |

**El primero pasa solo con los ejemplos,** ya que todos caben en una parte pequeña.

**La salida.** El comando recibe un SIGTERM, como el de Docker, y tiene 10 segundos. `uv run` reenvía la señal: la última línea del consumer lo dice. Estos casos dan un error propio, con el final del log: un consumer que sale antes del final, uno con el offset quieto por 60 segundos, uno que no escucha la señal, y un comando que termina y deja su consumer en marcha. Un log que dice que perdió líneas también es un error, ya que no se puede comparar. Un SIGTERM al propio script, en medio del trabajo, no dejó proceso, contenedor, volumen ni red.

**No verificado:** un consumer dentro de un contenedor propio. Si el script tiene que matarlo, mata el comando `docker`, y el contenedor puede quedar. Tampoco verifica las otras líneas del log, como los avisos.

**Tiempo:** el script tarda unos 25 segundos con un consumer, y sus pruebas, alrededor de 1 minuto. Se ejecutan en el CI después de las del cliente Kafka, que eran las primeras en terminar.

**Un límite que nadie escribió en su momento:** 137 de los 1.854 mensajes reales tienen otros ID, pero ninguno de ellos es otra fila del archivo. Así que solo los ejemplos de `records-v1.json` prueban los ID que cambian.

## Una prueba que falló una vez en `main`

26/12/2026. La CI de `main` falló después del merge del pull request 71, que solo tiene textos. Fue `test_the_right_client_passes`, de `check_run.py`: un cliente que tiene que esperar 100 ms antes de un nuevo intento pareció esperar 41. La sesión de planificación solo había mirado la CI del pull request. Quien lo vio fue la sesión del consumer en Python.

**La causa, hasta donde se sabe, está en la prueba, y no en el cliente.** La prueba cuenta desde que lee la línea del cliente, y no desde que el cliente la escribe. Si la lectura se atrasa, la espera parece más corta. El límite era de 50 ms, y esta vez fueron 59.

| Lo que se ejecutó | La espera más corta, vista por la prueba | La espera más corta, por el reloj del cliente |
|---|---|---|
| Una máquina libre, 132 esperas | 0,6 ms menos de lo pedido | Nunca menos de lo pedido |
| Una máquina ocupada, 288 esperas | 12 ms menos | Nunca menos de lo pedido |
| La línea leída 60 ms después, a propósito, 54 esperas | 60 ms menos, con el mismo error de la CI | Nunca menos de lo pedido |

**Lo que no se sabe:** nadie vio la lectura atrasada en la propia CI y, sin forzarla, un atraso de 59 ms no apareció aquí.

**La primera corrección estaba equivocada.** Con un límite de 150 ms, una prueba falló: un cliente que no espera nada había pasado. Eso mostró un hueco más antiguo en la verificación. Buscaba la primera conexión después de la lectura de la línea, y un cliente que no espera puede conectarse antes de eso. Entonces tomaba una conexión posterior, o ninguna. En una máquina ocupada, la verificación que estaba en `main` dejó pasar a ese cliente en 149 de 272 ejecuciones.

**La corrección** tiene dos partes. La verificación ahora toma la conexión siguiente por el orden, y no por la hora. Y el límite tiene un nombre, y es de 90 ms en las pruebas de la CI, por debajo de la espera más corta. Con el cliente de verdad, en la máquina que tiene el compilador, sigue en 50 ms. En una máquina ocupada, rechazó entonces al cliente que no espera en las 152 ejecuciones, y ninguna de las 168 esperas del cliente correcto. Con el cliente de verdad, todavía no se ejecutó de nuevo. El cliente que falló es uno pequeño, en Python, que ocupa el lugar del cliente en Rattle solo para probar la propia prueba.

### La misma verificación, con el cliente de verdad

26/12/2026. En la máquina que tiene el compilador, la verificación corregida se ejecutó con el cliente en Rattle: pasaron 39 de 40 casos. El que falló fue otro, `SIGTERM in the connect`, y de nuevo el error estaba en la prueba.

**Lo que pasó.** El caso llena la cola de un servidor, espera hasta ver al cliente intentando conectarse, y solo entonces envía el SIGTERM. No lo vio en 20 segundos. Mientras tanto, el cliente hizo lo que debía: desistió después de 10 segundos, intentó de nuevo y se detuvo con la señal.

**La causa.** La prueba cuenta las conexiones en espera en `/proc/net/tcp` antes de que llegue el cliente, y busca un número mayor. Mientras otras conexiones van y vienen, Linux puede dar la misma línea más de una vez. Entonces el primer número queda demasiado alto, y el cliente nunca se ve. En la ejecución que falló, nadie anotó el número: la causa concuerda con sus tiempos.

| Lo que se ejecutó, sin ningún cliente nuestro | Resultado |
|---|---|
| 29.280 lecturas de la tabla, con 3 conexiones en espera | 1.944 con líneas repetidas, y siempre las mismas 3 conexiones |
| La prueba antigua, 5.040 veces | 10 no vieron la conexión nueva |
| La prueba corregida, 6.720 veces | Todas la vieron, y ninguna antes de tiempo |

**La corrección:** la prueba compara cuáles son las conexiones, y no cuántas. Una prueba nueva repite las líneas a propósito, y falla sin ella. Con el cliente de verdad, `check_run.py` pasó entonces en 40 de 40 casos, y `check_connect.py`, que usa la misma función, en 51 de 51.

### La prueba de esa verificación también estaba mal

26/12/2026. El CI falló una vez más, en un pull request que solo tenía textos. Esta vez la verificación estaba bien: rechazó al cliente que no espera. Pero su prueba buscaba `took 0.` en el mensaje, y este decía `took -0.001 s`. La nueva conexión había llegado antes de que se leyera la línea, algo que la primera corrección había aprendido a aceptar, y la prueba no. El error es de la sesión de planificación, y viene de esa misma corrección.

En una máquina ocupada, con 4 núcleos, la prueba anterior falló 5 veces en 25, y la nueva, 0 en 24. Ahora busca el rechazo, y no el número.

## El consumer en Go: guardar en PostgreSQL

26/12/2026, en un contenedor en la nube con 4 núcleos, con Docker y sin el compilador de Rattle. Como antes, el asistente leyó los textos, y nada del código de los otros dos consumers.

**Lo que existe:** `go/internal/store` guarda los `records` en partes, según las reglas de las decisiones 5, 35, 42, 43 y 47. La [decisión 51](../adr/0051-how-go-sees-postgresql.es-419.md) dice cómo usa `pgx`. El programa y Kafka todavía no existen.

**Los textos tenían dos vacíos,** y el responsable del proyecto los cerró antes del código. Las frases con `from OFFSET to OFFSET` no decían cuál era cada offset. Y nada decía lo que cuenta el log de una parte ya guardada hasta la mitad: cuenta la parte entera, una vez. Los dos están en [la página del consumer](../consumer.es-419.md).

**La primera ejecución** dio las tablas que espera el archivo compartido, en partes de 1, 7 y 1.000 `records`, y la regla de los ID fue igual a la de un modelo sin SQL en 150 historiales al azar, después de cada mensaje. Antes de ella, una segunda lectura del código había encontrado un error: una fila que ya existía, dos veces en el mismo intento, detendría al consumer.

**El offset dentro de una parte,** que la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) solo tenía por la lectura de las reglas, se hizo de verdad: un `COMMIT` espera, un segundo consumer lee el offset viejo y tiene más `records`, y entonces el primero termina. El segundo sigue desde allí, y cuenta la parte entera.

**Un `COMMIT` que se queda sin tiempo se guarda.** `pgx` pide a PostgreSQL que cancele, PostgreSQL deja de esperar al segundo servidor, y la fila está allí. Se vio una vez con un programa desechable, con un límite de 1 segundo, y después en cada ejecución de la prueba que lo repite, más de 25. El siguiente intento lee el offset y encuentra la parte guardada. Para mantener un `COMMIT` en espera, las otras pruebas pasan por un intermediario que corta la conexión y no deja pasar ningún pedido de cancelación.

**Cada parte tardaba más que la anterior,** y ninguna prueba lo vio: de 0,25 s en los primeros 1.000 eventos a 1,92 s en los octavos. Lo vio una medición desechable. El índice estaba allí, pero PostgreSQL había guardado un plan de cuando la tabla estaba vacía. Ahora el tiempo queda entre 0,17 y 0,20 s, y una prueba cuenta las filas leídas sin índice.

**Roto a propósito:** 31 cambios, uno a la vez. La primera ronda encontró tres huecos en las pruebas: una duda que nunca termina, una señal que llega antes de la primera parte y un offset de antes de la parte. Cada uno ahora tiene una prueba, y 30 de los 31 se ven. El otro es `COLLATE "C"`, por el motivo que está [arriba](#pull-request-2-la-migration). Dos de los cambios son el `WHERE` de las versiones y el del offset, y esos quedaron como pruebas.

**Pruebas que fallaron, y por qué.** Todas las causas se conocen:

- **`pg_stat_activity` se quedó quieto:** dentro de una transacción, siempre da la primera respuesta. La prueba retenía una tabla y preguntaba en la misma conexión.
- **Pruebas sin relación fallaron juntas** en dos de las rondas con el código roto. Docker no tenía más direcciones: cada prueba creaba una red, y caben unas 30. Uno de los programas rotos había terminado sin limpiar nada, y dejó 12. Las pruebas ahora usan la red que Docker ya tiene.
- **El orden de un `map` de Go,** que es aleatorio, decidía si una prueba pasaba.

**Todavía sin probar:** PostgreSQL detenido o muerto en medio de una parte, y Kafka. Los dos vienen con el programa.

**Tiempo:** unos 40 minutos, con las roturas y los textos. La espera por el responsable del proyecto no cuenta.

## El consumer en Python se volvía más lento con cada parte

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. La sesión del consumer en Go encontró esto en su propio código, la sesión de planificación lo midió en el de Python, y el responsable del proyecto pidió la corrección. El código en Go no se leyó, solo la [decisión 51](../adr/0051-how-go-sees-postgresql.es-419.md).

**El problema:** PostgreSQL leía la tabla `earthquakes` entera con cada evento. No se vio ningún dato incorrecto. El riesgo es un tópico grande que se lee otra vez: una parte podría pasar su límite de 8 segundos e intentarse de nuevo sin fin. Nadie hizo que eso pasara.

Diez partes de 1.000 eventos nuevos, en una conexión, cada ronda con un PostgreSQL propio y nada más en marcha:

| | La primera parte | La última parte | Filas leídas sin índice |
|---|---|---|---|
| Antes, 2 rondas | 0,30 y 0,33 s | 2,27 y 2,13 s | 200.019.910 |
| Después, 2 rondas | 0,21 y 0,17 s | 0,21 y 0,20 s | 0 |

**La corrección** está en la [decisión 48](../adr/0048-how-python-sees-time-and-errors.es-419.md): la sesión tiene `enable_seqscan` apagado, y la regla de los ID busca sus filas por arrays. Cada uno por sí solo también se midió:

- **Solo `enable_seqscan` apagado:** ninguna fila se lee sin índice, y sigue lento. El `JOIN` lee el índice entero, 94.755.837 filas.
- **Solo los arrays:** depende de lo que PostgreSQL sabe de la tabla cuando hace el plan. Con una tabla que nunca se usó, fue rápido. Con una vacía después de `ANALYZE`, o una con 5 eventos, fue lento otra vez. La primera medición de aquí dio solo el caso rápido, y no coincidía con la de la sesión de planificación.

**Una tercera causa, que nadie había visto.** Con las dos correcciones, y una tabla que tenía 5 eventos al principio, el índice de los ID reemplazados se leía entero con cada evento: 1.797.000 filas en 6.000 eventos, y más con cada ID que se reemplaza. El tiempo todavía no lo mostraba. El motivo era un `IS NOT NULL` en la regla de los ID, la misma condición que tiene el índice. No hacía falta, y salió.

**La prueba cuenta las filas,** por un índice o no, en 1.000 eventos después de una tabla pequeña: unas 3 por cada evento, con un límite de 10. Cada corrección se deshizo, una a la vez:

| Qué se deshizo | Filas leídas |
|---|---|
| `enable_seqscan` apagado | 2.022.000 |
| Los arrays | 1.158.172 |
| La salida del `IS NOT NULL` | 52.100 |

**El resultado no cambió:** las tablas de los ejemplos compartidos, los 150 historiales aleatorios de los ID contra el modelo, y `compare_consumers.py` con el consumer en Python.

**Sin probar:** una tabla con más de 10.000 eventos, y un tópico lo bastante grande para pasar el límite de tiempo.

**Tiempo:** unos 15 minutos, con las mediciones y los textos.

## El cliente de Kafka en las caídas, y el caso que nadie había previsto

26/12/2026, en el mini PC. `librdkafka` había fallado en caídas de Kafka ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). El mantenedor pidió la contraprueba: las mismas caídas, con el cliente en Rattle, que no la usa.

### La medición

Una caída a la vez, sin nada más en marcha, y con el cliente como estaba en `main` (`bcf6eea`). Después de cada una, su archivo se comparó con lo que `kafka-dump-log.sh` dice del log. La mitad de las caídas encontró al cliente leyendo, y la mitad esperando `records` nuevos.

| Caída | Cuántas | Volvió solo | La vuelta más larga |
|---|---|---|---|
| Kafka muerto | 30 | 30 | 15,31 s |
| Kafka detenido | 30 | 30 | 4,74 s |
| Kafka muerto, anunciado como `127.0.0.1` | 10 | 10 | 15,22 s |
| Kafka muerto, anunciado como `localhost` | 10 | 10 | 15,21 s |
| Un broker falso con el error 5, sin broker y sin líder, ausente por 2 s, con la máquina libre | 30 | 30 | 1,01 s |
| Lo mismo, con la máquina ocupada | 30 | 30 | 1,03 s |

**En las 140 caídas, nada se perdió y nada se repitió.** El tiempo de un Kafka de verdad cuenta desde que se inicia. Necesitó hasta 12,6 de esos segundos para estar listo después de una muerte, y el cliente volvió como máximo 3,0 segundos después de eso. En el broker falso, el tiempo cuenta desde que vuelve a responder.

**El control del broker falso:** en 2 ejecuciones aparte, `strace` vio llegar al cliente los bytes exactos de la respuesta sin broker. En las 2 ejecuciones sin esa respuesta, el cliente no escribió su línea.

**Lo que hay que tener en cuenta:**

- Las caídas también usan `librdkafka`: un producer todo el tiempo y, después de la caída, un consumer que lee el log por un momento. Ningún otro cliente estaba en marcha.
- Una de las tres rondas de muertes y detenciones fue en la red del host. Las otras pasaron por el `proxy` de Docker.
- El broker falso acepta las conexiones y las corta. No las rechaza.

**Sin medir:** `librdkafka` en las mismas caídas en esta máquina, otras versiones de Kafka, más de un broker, un corte de energía, una red de verdad y ejecuciones largas.

### El caso que nadie había previsto

Una ejecución extra, que nadie había pedido, cambió un número del broker falso: ningún error en lugar del error 5. El cliente se detuvo del todo, y su programa de prueba solo decía `another fault`.

**La prueba formal estaba bien, y la regla no.** El cliente hizo lo que dice la especificación: se detiene si no hay exactamente un broker. La regla se hizo para un clúster con más de uno, y nadie pensó en ninguno. El código de Kafka 4.4.0 permite una lista vacía sin error por un tiempo muy corto, así que una caída que pasa sola podría dejar al cliente detenido. El mantenedor decidió que lo intenta de nuevo ([decisión 52](../adr/0052-no-broker-and-no-error.es-419.md)).

**No se vio a un Kafka de verdad hacerlo.** Se congeló por 20 segundos con `docker pause`, 8 veces, con 4.000 preguntas a su espera en cada una. Su propio log dice que se marcó como no disponible en todas, y el cliente volvió en todas. Las 32.000 respuestas tenían un broker. Las dos primeras versiones de este experimento estaban mal: una no preguntaba nada que Kafka pudiera leer, y la otra preguntaba demasiado tarde.

**El cambio** es una línea de la especificación y una del código. Las tres leyes vinieron antes, y con ellas se rechazó el código antiguo.

**Roto a propósito:** 9 cambios, todos rechazados.

| Lo que se cambió | Quién lo rechazó |
|---|---|
| El código: el antiguo, cualquier número de `brokers`, solo un broker, un límite de 60 segundos, y también otro líder | La prueba formal del código |
| El código y la especificación, con el mismo error: cualquier número de `brokers`, un límite de 60 segundos, y también otro líder | Las tres leyes |
| La especificación sin el `import` de `zero`, que entonces sería cualquier número | El propio verificador, y las leyes |

**Con tests:** `check_run.py` tiene 5 casos nuevos, y ahora son 45. Sin broker y sin error, con el líder -1 y con el líder 1, el cliente antiguo se detiene y el nuevo sigue desde el mismo offset. Con 8 de esas respuestas seguidas, las esperas crecen hasta 5 segundos, y un SIGTERM termina la última. Dos `brokers`, u otro líder, siguen deteniendo al cliente. `check_kafka.py` tiene el Kafka congelado, y ahora son 15 casos. El programa de prueba dice el motivo.

**Sin demostrar:** que Kafka nunca dé esa respuesta por otro motivo. En ese caso el cliente lo intenta para siempre, y solo sus eventos lo dicen.

### El Kafka congelado falló en la CI

26/12/2026. Después del merge de `main` en este pull request, la CI falló en el caso del Kafka congelado: `Kafka never marked the broker as unavailable`. El cliente, que en la CI es el pequeño en Python, había vuelto, sin perder ni repetir nada.

**El error estaba en la prueba.** Le exigía a Kafka algo que Kafka no siempre hace, y que ningún cliente decide.

| Dónde estuvo Kafka congelado por 20 s | Veces | Marcado como no disponible |
|---|---|---|
| El mini PC, en el experimento de arriba | 8 | 8 |
| La sesión de planificación, sin ningún cliente nuestro | 12 | 10 |
| El mini PC, con el cliente en Rattle y la prueba corregida | 18 | 18 |

**La causa probable** es el orden de dos cosas cuando Kafka se descongela: el `heartbeat` del broker, y la verificación de su atraso. Si el `heartbeat` viene primero, no hay atraso que marcar. Esto no se confirmó.

**La corrección:** cuántas veces se marcó es ahora una nota del caso, y no una falla. Que el cliente vuelva, sin perder ni repetir nada, sigue siendo obligatorio. En las 18 ejecuciones, volvió. Un Kafka que no se marca no apareció en el mini PC, así que ahí el cliente en Rattle no se vio con uno.

## El consumer en Go: Kafka y el programa

26/12/2026, en un contenedor en la nube con 4 núcleos, con Docker y sin el compilador de Rattle. Como antes, el asistente no leyó el código de los otros dos consumers.

**La biblioteca se eligió por sus caídas.** `franz-go` pasó por 15 de un Kafka real antes del plan, y ningún lector se quedó atrás. La [decisión 53](../adr/0053-how-go-reads-kafka.es-419.md) tiene los números, y lo que hace la biblioteca que nuestras decisiones no quieren.

**Lo que el responsable del proyecto cambió en el plan:** un lector quieto solo termina el programa después de dos preguntas seguidas, y las marcas de transacción no pueden parecer `records` en espera. Los dos casos tienen una prueba.

**Un límite que nunca se acabaría.** La primera versión se detenía por un tópico que falta después de 60 segundos, según la lectura del código. La prueba esperó sin fin: cada vez que terminaba nuestra propia espera de `records`, la biblioteca lo daba como un error, y la cuenta empezaba de nuevo. La pregunta que iba a confirmarlo tenía otro problema: la biblioteca pregunta otra vez por sí sola por el final de un log que no existe, y nunca dice que el tópico falta. Ahora pregunta por el tópico, por su nombre.

**Un índice leído entero.** El consumer en Python encontró, en el pull request 75, que una condición de la regla de los ID hacía que PostgreSQL leyera un índice entero para cada evento, y la sesión de planificación midió lo mismo aquí. La [decisión 51](../adr/0051-how-go-sees-postgresql.es-419.md) decía que apagar `enable_seqscan` bastaba, y no bastaba. La primera prueba para esto no vio volver la condición: ninguno de sus eventos había cambiado de ID, así que ese índice estaba vacío. Ahora la mitad de los eventos tiene otro ID.

**La frase del offset** ahora tiene el offset de antes de la parte, también después de uno dentro de ella.

**Con servidores reales:** PostgreSQL detenido y muerto en medio de una parte, dos veces cada uno; Kafka muerto dos veces y detenido una, con el consumer leyendo; el programa muerto hasta 8 veces; una señal en cinco momentos; una contraseña incorrecta, con un intento; otro log; y un tópico creado de nuevo. Ningún evento faltó ni se repitió.

**Lo que solo mostró una mirada al log real:** con Kafka congelado, el programa tardaba 2 segundos en salir, todos para cerrar la biblioteca. Después de guardar con lentitud, eso podía pasar de los 10 segundos de `docker stop`. Ahora espera medio segundo.

**Una prueba que falló una vez** mostró un defecto del programa. Mientras cerraba la biblioteca, un aviso salió después de la última línea, que tiene que decir por qué se detuvo el programa ([decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md)). La biblioteca avisa de una conexión desde una goroutine propia, y fue más lenta con la máquina ocupada. Ahora no se avisa nada más desde el momento en que empieza el cierre.

**La primera ejecución de la CI falló,** en la prueba que mata el programa: después de 8 muertes, no había nada guardado. El defecto era de la prueba. Mataba como máximo 0,9 s después del comienzo de una transacción, y una computadora ocupada tarda más que eso en cada parte. Con 50 procesos que piden el procesador, 6 de 8 vidas tampoco guardaron nada aquí. Y la transacción que veía la prueba era, a veces, la que había dejado el programa anterior. La sesión de planificación tuvo la misma falla. Ahora la mitad de las vidas termina solo después de que el offset avanza, y las otras en medio de la primera parte, después de que desaparece la transacción del programa anterior. Pasó 3 veces de 3 con esos 50 procesos.

**Roto a propósito:** 22 cambios en el lector y en el programa, uno a la vez. La primera ronda no vio uno, la espera para cerrar la biblioteca. Ahora tiene una prueba, y todos se ven.

**Los consumers en Python y en Go se compararon** con `scripts/compare_consumers.py`, uno después del otro: los ejemplos, una semana de terremotos reales y la versión desconocida. Cada columna de cada tabla, los rechazos, la cuenta y la última línea fueron iguales, entre sí y a lo que se espera.

**Sin probar:** una cuota, un CRC incorrecto, un corte de energía, Docker iniciando el programa otra vez y la biblioteca muda por sí sola, lo que nunca se vio.

**Tiempo:** unos 90 minutos, con las roturas y los textos, sin las mediciones del plan.

## El decodificador de los mensajes

25/12/2026, en el mini PC, con el compilador. `rattle/event` convierte los bytes de un record en los campos de la versión 1, o dice que están mal formados o que son de otra versión. La [decisión 50](../adr/0050-the-proof-is-against-how-a-message-is-written.es-419.md) tiene las tres respuestas y lo que está demostrado. Quien mantiene el proyecto aprobó la especificación antes de cualquier código. El asistente leyó solo los textos y los ejemplos, y nada del código del producer ni de los otros consumers.

**La definición dice cómo se escribe un mensaje, y no cómo se lee.** La demostración pasa por una segunda definición, que lee, y muestra que las dos coinciden en ambos sentidos. El bucle de los otros ID no necesitó ninguna demostración a mano.

**Lo que apareció en los textos:** la decisión 12 y la página del formato decían que el mismo código podía leer las strings del cliente de Kafka. No puede, porque para Kafka un tamaño de -2 también es nulo.

**UTF-8 contra Python.** 413 filas, escritas por `scripts/rattle_testdata.py`, dicen qué últimos bytes acepta Python después de los primeros. `decode` intenta los 256 en cada fila, 105.728 textos en total, y dio la misma respuesta en todos.

**Roturas a propósito.** 24 cambios solo en el programa: la demostración rechazó todos. Después, 4 con el mismo error también en la definición que lee, y que la que escribe no puede decir: un tamaño de -2 como nulo, un bit desconocido de `flags` ignorado, un número que falta y no es 0, y el último ID perdido. La demostración también rechazó estos. Los últimos 10 tenían el error en el programa y en las dos definiciones, y la demostración aceptó todos:

| El mismo error en todo | Cuántas pruebas fallaron |
|---|---|
| Latitud y longitud intercambiadas | 7 |
| `updated` y `time` intercambiados | 7 |
| `place` y `magnitude_type` intercambiados | 8 |
| `event_type` y `status` intercambiados | 8 |
| Los dos bits de `flags` intercambiados | 4 |
| Un número que falta es -1 | 2 |
| Una string nula tiene tamaño -2 | 4 |
| No se revisa el UTF-8 | 5 |
| La versión 0 está mal formada | 2 |
| Se pierde el número de la versión desconocida | 2 |

**Dos de los 24 estaban mal al principio:** el build falló porque la copia cambiada no compilaba, y no por la demostración. Se hicieron de nuevo.

**Tiempo:** unos 20 minutos desde el primer archivo hasta los textos, con unos 16 intentos de la demostración. La especificación no se cronometró.

## El validador

26/12/2026, en el mini PC, con el compilador. `check`, en `rattle/event`, dice qué hacer con un record: guardar el evento, rechazarlo por uno de los 18 motivos, o detenerse. La [decisión 54](../adr/0054-each-defect-is-defined-alone.es-419.md) tiene las respuestas y lo que está demostrado. Quien mantiene el proyecto aprobó la especificación antes de cualquier código, y primero se compiló sola: nada tuvo que cambiar. El asistente no leyó nada del código de los otros consumers.

**La definición dice cada defecto solo, y su orden aparte.** La demostración pasa por una segunda definición, que encuentra el primer defecto, y muestra que es el de la primera definición.

**Un hueco en el archivo compartido:** ningún record de `testdata/records-v1.json` tiene el `time` del terremoto exactamente en un límite. Las pruebas en Rattle ahora intentan los dos límites de cada número, y uno más de cada lado. El archivo no cambió, porque es de los tres consumers.

**Roturas a propósito.** 67 cambios, cada uno en una copia:

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas lo vieron |
|---|---|---|---|
| Solo en el programa | 38 | 38 | 0 |
| También en la definición que encuentra | 5 | 5 | 0 |
| También en toda la especificación, o en los textos de los motivos | 24 | 1 | 23 |

La primera línea tiene la clave y la hora del record revisadas antes de la versión, cada una sola y las dos juntas.

En la última línea, la demostración rechazó latitud y longitud intercambiadas. Los límites de un `Event` se demuestran a partir de una lista escrita aparte, y una longitud no cabe en los de una latitud. Aceptó todos los demás, como tiene que ser:

| El mismo error en todo | Cuántas pruebas fallaron |
|---|---|
| Un límite equivocado por uno, 9 cambios: los dos años, la latitud, la longitud, los dos de la profundidad, los dos de la magnitud y los bytes del ID | 2 a 8 en cada uno |
| `time` antes de `updated` | 2 |
| Longitud antes de latitud | 2 |
| El carácter cero antes de un ID largo | 1 |
| La hora del record antes de la clave | 5 |
| El carácter cero no se busca en uno de los textos, 7 cambios | 1 en cada uno, y 2 en `other_ids` |
| Se busca el carácter `0` en su lugar | 8 |
| `place` y `magnitude_type` intercambiados | 30 |
| Los textos de dos motivos intercambiados | 4 |

**Dos cambios estaban mal al principio.** Un ID vacío después de uno largo no cambia nada, porque ningún ID es las dos cosas. Y latitud y longitud se intercambiaron primero solo en una parte de los lemas. El primero se reemplazó, el segundo se completó, y todos se ejecutaron otra vez.

**Tiempo:** unos 50 minutos desde el primer archivo hasta el final de los cambios, con unos 18 intentos de la demostración. La especificación no se cronometró.

## La hora del terremoto exactamente en los límites

26/12/2026, en el mini PC. Esto cierra el hueco que [el validador](#el-validador) encontró. `testdata/records-v1.json` tiene dos `records` más, los dos guardados: un terremoto en el primer milisegundo del año 1, y uno en el último milisegundo del año 9999. Son 98 en total, y el consumer ahora se detiene en el offset 96. Los tres consumers aceptaron los `records` nuevos, y nada en su código cambió.

**Roturas a propósito:** los límites de la hora del terremoto, y solo de ella, cada uno equivocado por uno, en copias de los consumers en Python y Go. Las pruebas compartidas se ejecutaron con el archivo nuevo y con el anterior, y dieron lo mismo en los dos lenguajes:

| El cambio | Con el archivo anterior | Con el archivo nuevo |
|---|---|---|
| El primer año empieza 1 ms después | No lo vieron | Lo vieron |
| El primer año empieza 1 ms antes | Lo vieron | Lo vieron |
| El último año termina 1 ms antes | No lo vieron | Lo vieron |
| El último año termina 1 ms después | Lo vieron | Lo vieron |

Con el archivo nuevo, las pruebas de las tablas también vieron los cuatro.

## El cliente pide no leer tablas enteras

26/12/2026, en el mini PC, con el compilador. El SQL del consumer necesita `enable_seqscan` desactivado en su sesión, como en Python y Go, y el cliente en Rattle no podía hacerlo. Ahora lo pide en el primer mensaje, si el programa quiere. La [decisión 55](../adr/0055-the-client-asks-not-to-read-whole-tables.es-419.md) tiene las opciones y lo que está probado.

**Los bytes son los de libpq,** que tiene su propia manera de pedirlo, capturados con un PostgreSQL 19 de verdad. Si no se pide nada, el mensaje es el de antes.

**En un PostgreSQL 19 de verdad,** `current_setting('enable_seqscan')` da `off` en la sesión que lo pidió, también después de una transacción, y `on` en las otras. El usuario de esa sesión no es dueño de ninguna tabla.

**Roturas a propósito.** 13 cambios, cada uno en una copia, y una copia sin cambios, que pasó todo:

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas lo vieron |
|---|---|---|---|
| Solo en el programa | 7 | 7 | 0 |
| También en la especificación | 6 | 0 | 6 |

| El mismo error en los dos | Los bytes de libpq | El PostgreSQL de verdad |
|---|---|---|
| La opción cuando nadie la pide, y ninguna cuando alguien la pide | Lo vieron | Lo vio |
| `on` en lugar de `off` | Lo vieron | Lo vio |
| El nombre de la configuración con una letra equivocada | Lo vieron | Lo vio: `42704`, y ninguna conexión |
| La opción después del nombre del programa | Lo vieron | No lo vio: el orden no cambia nada ahí |
| El cliente nunca la pide | No lo vieron | Lo vio |
| El cliente pide lo contrario de lo que el programa quiere | No lo vieron | Lo vio |

Los dos últimos son errores del cliente, y los bytes de libpq solo prueban el mensaje. Así, cada una de las dos pruebas ve algo que la otra no ve.

**Una meta quedó abierta al principio,** después del `if` que agrega la opción. Una función pequeña, solo para eso, la cerró, sin cambiar la especificación.

## Una parte que se quedó sin tiempo en las pruebas en Go

26/12/2026, en un contenedor en la nube con 4 núcleos. La CI de `main` falló después del merge del pull request 81, que no cambia nada en `go/`. Fue `TestLargePart`, con `timeout: context deadline exceeded`: una parte no terminó en los 8 segundos del programa.

**La causa probable** es la cantidad de pruebas al mismo tiempo. La sesión de planificación midió una parte de 1.000 `records`: 0,3 s con la prueba sola, y hasta 2,5 s con todas, en más de 40 contenedores. La CI tarda casi el triple, y esa fue la ejecución más lenta de seis. La falla no se vio otra vez, ni allí ni aquí, así que la causa no está confirmada.

**La corrección está en las pruebas, y el programa conserva sus 8 segundos.** Las pruebas que no son sobre el límite ahora tienen uno de un minuto, y una prueba cuida los 8 del programa. Ninguna prueba se repite sola.

**La misma dependencia estaba en más lugares,** todos en las pruebas:

- Algunos límites de 1 a 3 segundos, que existen para agotarse, también tenían que alcanzar para lo que viene antes de la espera. Ahora tienen 5.
- El lector de Kafka contaba 1 segundo sin nada en pruebas que no son sobre eso. Una respuesta lenta parecería una biblioteca muda.
- La prueba de Kafka congelado comparaba el tiempo del cierre con un número fijo. Una versión que comparaba dos cierres lado a lado falló dos veces en las ejecuciones completas, también después de corregir la primera explicación. Por su código, la biblioteca solo tarda ese segundo si tiene una sesión de lectura abierta con Kafka, y no se sabe por qué a veces no la tenía. La prueba ya no depende de eso: tiene una biblioteca que nunca termina de cerrarse, y ningún Kafka.

**Dos comprobaciones habían quedado demasiado flojas,** y la sesión de planificación lo descubrió rompiendo el programa a propósito. Con 20 s para que la biblioteca se cierre, la prueba todavía pasaba, porque esperaba hasta 90 s. Con la parada 15 s atrasada después de una señal, otra pasaba, porque aceptaba 30 s. Las dos ahora aceptan 5 s, lo que cabe en los 10 de `docker stop`, y el medio segundo de la biblioteca también se comprueba. Con las mismas dos roturas, las pruebas ahora fallan.

**Lo que quedó como está:** las pruebas del programa entero usan los 8 segundos, porque allí el propio programa intenta otra vez una parte que se queda sin tiempo, como en la vida real. Solo fallan si ninguna parte cabe en eso.

**Menos contenedores también es más rápido.** La ejecución entera en Go, con cada cantidad de pruebas al mismo tiempo en cada paquete:

| `-parallel` | Contenedores al mismo tiempo, como máximo | Tiempo total de cada ejecución |
|---|---|---|
| 16, como era | 40 | 132 y 122 s |
| 8 | 34 | 121 y 126 s |
| 6 | 28 | 117 s |
| 4 | 20 | 109, 109 y 119 s |
| 3 | 16 | 115 y 111 s |
| 2 | 12 | 103, 113 y 104 s |
| 1 | 6 | 157 s |

Ahora es 2. Con 16, la parte más lenta de `TestLargePart` tardó 2,1 y 2,0 s, en dos ejecuciones. Con 2, tardó 0,4 y 0,3 s. En la CI, las 10 ejecuciones que pasaron con 16 tardaron de 2 min 13 s a 3 min 45 s, con un promedio de 2 min 52 s. Las 6 primeras con 2 tardaron de 2 min 9 s a 3 min 20 s, con un promedio de 2 min 38 s. La máquina de la CI varía mucho, y son pocas ejecuciones para afirmar que allí es más rápido.

**Tiempo:** unos 50 minutos, la mayor parte en las mediciones.

## El SQL del consumer en Rattle

26/12/2026, en el mini PC, con el compilador. `rattle/consumer` transforma los registros de una parte en los comandos de su transacción, sin IO. La persona que mantiene el proyecto aprobó la especificación antes de cualquier código. El asistente escribió el SQL a partir de las decisiones y del modelo de datos, y no leyó ni el de Python ni el de Go. La [decisión 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md) tiene lo que está probado y lo que no.

**Las tablas,** con un PostgreSQL 19 de verdad y el programa probado, en 18 segundos: 36 de 36 casos. Los registros compartidos dejan las filas correctas en partes de 1, 7 y 1.000, y 150 historiales aleatorios de los ID, con 12 mensajes cada uno, coinciden con un modelo que no tiene SQL.

**Filas leídas por evento,** en 1.000 eventos. El programa mantiene su conexión, así que sus planes son los de los primeros comandos:

| La tabla | Filas leídas |
|---|---|
| Vacía cuando se hicieron los planes | 4,6 |
| Pequeña, y analizada | 4,7 |
| Vacía, y después 20.000 terremotos llegaron por otra conexión | 4,6 |
| Pequeña, analizada, y después los mismos 20.000 | 4,7 |

**En dos de las primeras ejecuciones, una de las dos primeras tablas dio 6,2 o 6,5,** y el error era del script. PostgreSQL publica lo que leyó cada conexión con algún retraso, y el script había leído tablas enteras, para verificarlas, en la misma conexión que contaba. Sus filas parecían entonces filas del programa. Con el script como estaba, 3 de 3 ejecuciones dieron 6,1 o 6,2. Con `pg_stat_force_next_flush()` antes de cada conteo, 3 de 3 dieron 4,6, y la diferencia fue exactamente las 1.636 filas que el script había leído. El script ahora lo hace.

**Roturas a propósito.** 35 cambios, cada uno en una copia, y una copia sin cambios, que pasó todo:

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las tablas lo vieron | Nadie lo vio |
|---|---|---|---|---|
| Solo en el programa | 13 | 13 | 0 | 0 |
| Solo en el SQL | 17 | 0 | 17 | 0 |
| También en la especificación | 5 | 1 | 4 | 0 |

- **`occurred_at` y `updated_at` intercambiados** en el programa: la demostración rechazó. Intercambiados en el SQL, o también en la especificación: las tablas lo vieron.
- **Una versión antigua que toma el lugar de una nueva,** y **el offset sin el `WHERE`:** las tablas vieron los dos.
- **El offset antes de los eventos,** también en la especificación: el lema que dice que es el último comando rechazó. Las tablas solas no podrían verlo, porque todo es una transacción. El número del comando que falló lo muestra.
- **Dos errores que dejan las tablas correctas** solo los vio el conteo de las filas: un `join` en lugar de un array, y una búsqueda a la que ningún índice le sirve. Cada uno leyó más de 260 filas por evento.
- **El orden de los ID sin `COLLATE "C"`** no lo vio nadie al principio, porque nuestra base de datos ya tiene ese orden. Los 150 historiales ahora se ejecutan en una base creada con el orden del inglés, en la que `a` va antes de `B`, y lo ven.

**Una de las 13 estaba mal al principio:** el build falló porque la copia había perdido un bucle que su invariante nombra, y no por la especificación. Se hizo de nuevo.

**El orden de los registros vino después de una revisión.** El texto de `rows` decía que los registros vienen en orden, pero su contrato no lo exigía, así que quien llama podría hacer retroceder el offset sin ninguna queja. Ahora el contrato lo exige. Lo que hace `rows` no cambió. Dos lugares tuvieron que cambiar: una prueba en Rattle, y un caso de `scripts/check_sql.py` que enviaba un offset menor que el de la base de datos.

Otras 10 roturas a propósito, todas rechazadas por la demostración, y dos copias correctas, que pasaron:

| Dónde estaba el error | El primer offset no es menor que el de la base | Cada offset es mayor que el anterior | Ninguno viene dos veces |
|---|---|---|---|
| En la especificación, que deja de exigirlo | Rechazó | Rechazó | Rechazó |
| En el programa de prueba, que deja de verificarlo | Rechazó | Rechazó | Rechazó |
| En quien llama con los registros equivocados | Rechazó | Rechazó | Rechazó |

La décima es el programa de prueba sin ninguna verificación. Una especificación que acepta el mismo offset dos veces habría pasado al principio. Un lema nuevo, que dice que todo registro viene después de todos los anteriores, es lo que la rechaza.

## La configuración, con las mismas reglas en los tres consumers

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. La página del consumer decía cuáles son las variables, y no lo que acepta cada una. Por eso los consumers en Python y en Go, cada uno escrito a partir de los textos, habían llenado el vacío de dos maneras:

| El valor | Python | Go, antes |
|---|---|---|
| `TREMOR_TOPIC` solo con `.` o `..`, que Kafka rechaza | Rechazado | Aceptado |
| Un puerto como `000009092` | Rechazado | Aceptado, como 9092 |
| Las frases de una contraseña que falta, de una incorrecta y de un tópico incorrecto | Las suyas | Las suyas |

**Las reglas y las frases exactas** ahora están en la [página del consumer](../consumer.es-419.md#configuración), en lugar de `VARIABLE WHY`. Las frases son las del consumer en Python. `testdata/settings-v1.json` tiene valores buenos e incorrectos de cada variable, y lo que tiene que salir. Las pruebas de los dos programas los prueban todos, y una prueba compara sus frases con la página en los tres idiomas. El consumer en Rattle todavía no tiene configuración, y va a leer el mismo archivo.

**En el producer,** una `TREMOR_KAFKA_PORT` vacía daba la dirección `localhost:`, sin puerto. Ahora cuenta como ausente, como dice la página.

**La página también dice dos cosas que los dos programas ya hacían:** un problema con Kafka sale una vez por cada tipo de error en una caída, y de nuevo cada 30 segundos; y `trying again` vale también para un PostgreSQL que no está al principio.

**Roto a propósito:** cada límite, carácter, valor inicial, frase y el orden de la verificación, uno a la vez, 46 veces en Python y 42 en Go. Las pruebas los vieron todos.

## El consumer en Go comprueba el orden de cada record

26/12/2026, en un contenedor en la nube con 4 núcleos. El de Python ya comprobaba cada record, y el de Rattle lo prueba. El de Go le creía a la biblioteca. Ahora se detiene si un offset vuelve atrás, y no guarda nada de esa entrega ([decisión 53](../adr/0053-how-go-reads-kafka.es-419.md)).

**Lo que no ve:** por su código, la propia `franz-go` deja fuera un record con un offset menor que el que espera. Un offset repetido en un lote nunca llega a nuestra comprobación. Esta sirve para una biblioteca que entrega otra vez lo que ya dio, lo que nunca se vio.

**Puesto a prueba:** un offset que se repite y uno que vuelve atrás, en una entrega y de una a la otra, también en marcas de transacciones reales, y huecos que pasan.

**Roto a propósito,** de tres maneras: sin la comprobación, con una que acepta el mismo offset dos veces y con una que rechaza los huecos. Las pruebas las vieron todas.

**Ninguna falsa alarma en las caídas.** Cada uno de tres servidores reales de Kafka fue muerto dos veces y detenido dos veces, con 8 lectores y `records` que llegaban hasta el momento de la caída. En las 12 caídas, todos los lectores recibieron todos los `records`, en orden: unos 80.000 en cada servidor. Esto se ejecutó una vez.

**Tiempo:** unos 25 minutos.

## Las decisiones del programa en Rattle

26/12/2026, en el mini PC, con el compilador. El programa del consumer viene en cinco pull requests, y este es el primero: qué hacer después, sin IO. La [decisión 57](../adr/0057-the-database-and-the-client-have-two-offsets.es-419.md) tiene las reglas y lo que está demostrado.

**Primero, un borrador que no fue a `main`.** La función que guarda tiene que conservar una conexión con PostgreSQL entre dos llamadas, y el cliente de Kafka solo le presta el programa. Una conexión se tiene que cerrar exactamente una vez, y el compilador rechaza un programa que olvida alguna. Nadie había intentado las dos cosas juntas aquí. Cabe: la función saca la conexión, la usa, y devuelve lo que quedó. La demostración dice que el lugar está vacío en ese momento, así que ninguna conexión se pierde ahí. Un contrato con las llamadas al sistema dice que cada vez usa la conexión que tiene, o abre una nueva solo si no tiene ninguna.

- **Roturas a propósito:** 8 cambios, todos rechazados. El compilador rechazó 4: la última conexión olvidada, cerrada dos veces, nunca sacada, y una nueva abierta encima de la vieja. La demostración rechazó los otros 4.
- **Con un Kafka y un PostgreSQL reales:** dos ejecuciones, cada una con la conexión cortada 3 veces y PostgreSQL matado una vez. `strace` vio 11 conexiones abiertas, contando las que fueron rechazadas, cada una cerrada una vez, y ningún `close` de algo que ya estaba cerrado.

**Las decisiones,** rotas a propósito: 17 cambios, cada uno en una copia, y una copia sin cambios, que pasó.

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas lo vieron | Nadie lo vio |
|---|---|---|---|---|
| Solo en el programa | 11 | 11 | 0 | 0 |
| También en la especificación | 6 | 3 | 3 | 0 |

- **La demostración rechazó,** también con la especificación cambiada: una parte dada por guardada con un offset más allá de su final, un registro de más contado como guardado, y el próximo offset dicho al cliente con registros por guardar.
- **Solo las pruebas lo vieron,** con la especificación cambiada: un rechazo de otro log que se ignora, un último registro comparado sin su clave, y una parte descartada por una versión desconocida después de ella.

**Cuatro de los rechazos no valieron al principio.** El cambio solo había quitado un nombre que la demostración usaba, así que el build falló por el motivo equivocado. Se hicieron de nuevo, con la demostración adaptada. Tres siguieron rechazados, o resultaron imposibles. El cuarto, el de la parte descartada, pasó la demostración, y las pruebas lo vieron.

## La configuración y las frases del consumer en Rattle

26/12/2026, en el mini PC, con el compilador. La segunda parte del programa, todavía sin IO: lo que lee del entorno y lo que escribe en el log. Las reglas y las palabras son las de la [página del consumer](../consumer.es-419.md).

- **La configuración está demostrada.** Lo que se acepta siempre es bueno, tenga lo que tenga el entorno: una contraseña que no está vacía y solo tiene ASCII imprimible, un tópico de 1 a 249 caracteres permitidos, y puertos de 1 a 65535. Si más de una variable está mal, la primera de la página da el error, y el error nunca tiene el valor.
- **Los números del log están demostrados:** son los que deben ser, en dígitos decimales. La biblioteca de Rattle ya dice cuáles son.
- **Las palabras se ponen a prueba, y no se demuestran.** Un script toma cada frase de la página y escribe una prueba para ella, como hace con los 66 casos de `settings-v1.json`. Si alguien cambia la página, o agrega una frase, una prueba en Python falla hasta que la de Rattle la siga.
- **De un error de PostgreSQL solo sale el código,** si tiene 5 letras mayúsculas o dígitos. Si no, el log dice `connection` en su lugar. Esa verificación está demostrada. Que no sale nada más del servidor está puesto a prueba, con un error que tiene una contraseña en su texto.

Roturas a propósito: 28 cambios, cada uno en una copia, y una copia sin cambios, que pasó.

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas lo vieron | Nadie lo vio |
|---|---|---|---|---|
| En el programa, donde hay demostración | 13 | 13 | 0 | 0 |
| En las palabras, que no se demuestran | 9 | 0 | 9 | 0 |
| También en la especificación | 6 | 3 | 3 | 0 |

- **La demostración rechazó,** también con la especificación cambiada: el puerto 0, un tópico de 250 caracteres y una contraseña que no es ASCII. El lema que dice qué es una buena configuración tiene esos límites.
- **Solo las pruebas lo vieron,** con la especificación cambiada: un tópico llamado `..`, un puerto de 6 dígitos y un código con letras minúsculas. Ningún lema tiene esas reglas, que vienen de la página.

**Una prueba que falló una vez, y no por esto.** En una de las ejecuciones completas de Python, `test_the_rule_of_the_ids_uses_the_index` falló, y después pasó en todas las otras. Le pregunta a PostgreSQL cómo ejecutaría el SQL del consumer en Python en una tabla vacía. Si la limpieza automática de PostgreSQL, llamada `autovacuum`, pasa antes por la tabla vacía, el plan cambia a otro índice. La sesión de planificación encontró la causa y la reprodujo con la limpieza real. El SQL de los consumers en Go y Rattle no tiene esto. La prueba no cambió aquí.

## La regla de los ID en Python, corregida otra vez

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. La sesión de planificación midió el comando de los ID en el consumer en Python, y todavía podía leer un índice entero con cada evento. El responsable del proyecto decidió que los tres consumers usan el de Rattle, en la [decisión 58](../adr/0058-one-command-for-the-rule-of-the-ids.es-419.md).

**La causa es el momento del plan.** PostgreSQL guarda el plan de un comando que se repite, y lo hace con lo que sabe de la tabla en ese momento. Con casi ninguna fila, dos índices parecen costar lo mismo, y tomaba el equivocado: todo `earthquakes_pkey`, para buscar quién apunta a un ID. Las filas leídas en 1.000 eventos, sin nada que limpiara la tabla en el medio:

| La tabla cuando empieza la sesión | El comando de antes | El de Rattle |
|---|---|---|
| Nueva | 3.297 | 3.297 |
| Vacía, después de `VACUUM` o `ANALYZE` | 3.297 | 3.297 |
| 1 fila, después de `ANALYZE` | 554.198 | 3.297 |
| 2, 3 o 5 filas, después de `ANALYZE` | 3.297 | 3.297 |
| 1, 2, 3 o 5 filas, después de `VACUUM` | De 554.198 a 558.198 | 3.297 |

**La prueba de la primera corrección no lo veía.** Empezaba con 5 filas después de `ANALYZE`, que es uno de los casos buenos. Ahora tiene tres comienzos, y el pequeño tiene 1 fila. Con el comando de antes, lee 2.109.497 filas en 2.000 eventos, y falla.

**Una tabla vacía no hace daño,** ya que el plan que queda se hace después de algunas ejecuciones, cuando ya hay filas.

**Una prueba que fallaba a veces** tiene la misma causa. `test_the_rule_of_the_ids_uses_the_index` pide un plan con la tabla vacía, y la limpieza automática de PostgreSQL podía pasar por ella antes. Después de un `VACUUM` hecho a propósito, falla todas las veces con el comando de antes. Ahora se ejecuta en los tres comienzos, y pasa en todos.

**Roto a propósito:** la sesión sin `enable_seqscan` apagado, el `JOIN` de la primera versión, y dos cambios pequeños en el texto del comando. Las pruebas vieron cada uno.

**El resultado no cambió:** los 150 historiales aleatorios de los ID, las tablas de los ejemplos compartidos, y `compare_consumers.py` con Python y Go, que dio igual.

## La verificación de las esperas falló otra vez

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. `test_the_right_client_passes` falló dos veces más en el CI, en cambios que no lo tocan. Es el error de la [primera vez](#una-prueba-que-falló-una-vez-en-main): la línea del cliente se lee con atraso, así que su espera parece más corta.

| Dónde | La espera | Lo que vio la verificación | De cuánto fue el atraso, si la causa es esta |
|---|---|---|---|
| `main`, después del pull request 71 | 100 ms | 41 ms | 59 ms |
| `main`, después del pull request 90 | 100 ms | 0 ms | 100 ms |
| Pull request 91 | 200 ms | 96 ms | 104 ms |
| Pull request 91 | 1.500 ms | 1.399 ms | 101 ms |

**Un límite mayor no era la respuesta.** La primera corrección aceptaba 90 ms menos que la espera, y el atraso no tenía motivo para quedar por debajo de eso. El límite tampoco podía crecer: con 100 ms, un cliente que no espera nada pasaría. La sesión de planificación repitió el error leyendo las líneas con 120 ms de atraso, y esta también.

**El tiempo mínimo ahora cuenta desde algo que viene siempre antes de la espera,** y no desde la línea. Así, una línea atrasada solo hace más largo el tiempo:

- **Antes de una nueva conexión,** cuenta desde lo último que el broker falso hizo en la que se perdió.
- **Cuando la función pide intentar de nuevo,** cuenta desde el Fetch que trajo los `records`. Puede haber muchas esperas antes del próximo Fetch, así que se suman.

El tiempo máximo se sigue contando desde la línea. El límite de 50 o 90 ms ya no está. Lo que queda es 1 ms por cada espera: el reloj del cliente en Rattle solo tiene milisegundos enteros, así que una espera correcta de 100 ms puede tardar 99,1.

**Con las líneas leídas 120 ms después, a propósito,** en una prueba, el cliente correcto pasa, y con la cuenta de antes fallaba. Se rechazaron un cliente que no espera y uno que espera solo la mitad.

**Un caso más tenía la misma causa,** y lo encontró la sesión de planificación: `SIGTERM in the wait of a new try`. Mandaba la señal al leer el primer `retry`, cuya espera tiene solo 100 ms. Con la línea atrasada, la espera ya había terminado, y el cliente correcto se rechazó en 10 de 10 rondas. Ahora la señal va en la quinta espera, de 1,6 segundos, y el caso está en la prueba de las líneas atrasadas.

**Los 26 casos que se ejecutan en el CI** se probaron entonces a mano con todas las líneas atrasadas, 3 veces cada uno. Con 120 ms, el cliente correcto pasó en todos. Con 200 ms, pasó en 25: `SIGTERM in the function, which saved all` se rechazó una vez en 3, y 16 veces en otras 20 rondas. Con 150 ms, pasó en las 20. Con 400 ms, pasó en 23. Los otros tres mandan la señal en un momento que entonces ya terminó: `nobody listens`, `SIGTERM in the function, which saved all` y `SIGTERM in the wait of the function, with records in memory`. Quedan como están, ya que el mayor atraso en el CI fue de 104 ms.

**Con la máquina ocupada,** con 8 programas que nunca paran en 4 núcleos: el cliente correcto pasó en las 75 rondas, el que no espera se rechazó en las 50, y el que espera la mitad de lo que pidió la función, en las 12.

**De dónde viene el atraso, aquí.** Sin forzar nada, la lectura se atrasó hasta 91 ms con la máquina libre, y hasta 109 con la máquina ocupada. Mientras Python crea un proceso, nada más se ejecuta en él, ni quien lee las líneas, y esta prueba crea unos 80 en pocos segundos. La mayoría de los mayores atrasos cayó dentro de uno de esos momentos, y con la máquina ocupada los tres más largos tardaron 100 ms cada uno. Otra idea, el turno de cada `thread`, se probó y no cambió el atraso.

**Lo que no se sabe:** nadie vio el atraso en el propio CI, así que esta es solo la causa probable allí. Tampoco se sabe por qué queda tan cerca de 100 ms.

**Todavía sin probar:** el cliente en Rattle con la cuenta nueva. Solo la máquina con el compilador puede hacerlo.

## El consumer en Go usa el SQL del consumer en Rattle

26/12/2026, en un contenedor en la nube con 4 núcleos. El responsable del proyecto decidió que los tres consumers usan el mismo texto para la regla de los ID, por la [decisión 58](../adr/0058-one-command-for-the-rule-of-the-ids.es-419.md), para que la Fase 7 compare los programas. Para eso, el asistente leyó ese texto en el código en Rattle. También vio los otros comandos del mismo archivo, y no usó nada de ellos.

**El texto en Go no tenía ningún defecto.** La sesión de planificación midió los dos con 200.000 filas y el mismo cliente: la mediana de 1.000 eventos fue de 427 ms con el de Go y de 317 ms con el de Rattle.

**`pgx` acepta el texto como está,** sin ningún tipo de más. Una prueba lee el archivo en Rattle y compara los dos. Las tablas compartidas, los 150 historiales al azar y `compare_consumers.py`, con Python y Go, salieron igual que antes.

**Las filas leídas** ahora se cuentan a partir de cuatro comienzos: una tabla nueva, una vacía después de `VACUUM` y pequeñas después de `ANALYZE`, con 1 y con 6 filas. La prueba comprueba cuántas filas cree PostgreSQL que hay, y apaga la limpieza automática en esa tabla. En los cuatro, 2.000 eventos leen 9.000 filas por la clave, y ninguna de otra forma.

**Cada tabla pequeña ve un defecto que la otra no ve.** La primera versión solo tenía la de 6 filas. La sesión de planificación vio que el texto que tenía el consumer en Python pasa a partir de ella, y solo se ve a partir de 1 fila. Con 1 en lugar de 6, la condición `IS NOT NULL`, que el texto en Go tuvo una vez, dejó de verse. Por eso quedan las dos.

**Una señal tiene 10 segundos,** el límite de `docker stop`, en las pruebas del programa entero. Esperaban hasta 90 s, así que un programa lento para salir pasaría.

**Roto a propósito,** de cinco maneras, y las pruebas las vieron todas:

| Lo que se cambió | Lo que lo vio |
|---|---|
| `AND superseded_by IS NOT NULL` en la regla | La comparación con Rattle, y 1.005.000 filas por los punteros, solo a partir de 6 filas |
| El texto que tenía el consumer en Python | La comparación con Rattle, y 2.754.177 filas por la clave, solo a partir de 1 fila |
| `enable_seqscan` encendido | Más de 8.000.000 de filas sin índice, en tres de los cuatro comienzos |
| Gana la versión más vieja | La comparación con Rattle, los historiales y las tablas compartidas |
| 15 s para salir después de una señal | La prueba de la señal |

**Tiempo:** unos 20 minutos.

## Dos casos después de "no se sabe", en el consumer en Go

26/12/2026, en un contenedor en la nube con 4 núcleos. La [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) no hablaba de un caso. No se había guardado nada, un `COMMIT` terminó con "no se sabe", y la base tiene entonces exactamente el primer offset de la parte. Los consumers en Go y en Rattle seguían desde ahí, y el consumer en Python se detenía. El responsable del proyecto decidió que los tres siguen. El texto de la decisión cambia con el consumer en Python, en otro pull request.

**El código en Go no cambia:** ya hacía esto, pero ninguna prueba lo mostraba. La nueva usa un PostgreSQL real. Pierde el primer `COMMIT` de un programa, y otro programa guarda `records` mientras tanto. La parte va del offset 2 al 3:

| El offset que encuentra entonces | Lo que la prueba exige |
|---|---|
| 1, antes de la parte | Se detiene |
| 2, el primero de la parte | La parte entera se guarda, y se cuenta una sola vez |
| 5, después del final | Se detiene |

**Roto a propósito,** de tres formas, con todas las pruebas del paquete:

| Lo que se cambió | Lo que lo vio |
|---|---|
| El primer offset también detiene (`<=` en lugar de `<`) | Solo la prueba nueva |
| Un offset antes de la parte no detiene | La prueba nueva y otras dos |
| Un offset después del final no detiene | La prueba nueva: el programa entra en pánico |

**El segundo caso** es el mismo offset con otro `last_record_time_ms`, cuando ya había algo guardado. El código solo mira el offset, y vuelve a intentar. El responsable del proyecto decidió que esto queda así, y que el consumer en Python hace lo mismo. Una prueba nueva cambia esa hora en la base después del `COMMIT` perdido: la parte se guarda, y se cuenta una sola vez. Una copia del código que también comparaba la hora se detuvo ahí, y solo esta prueba del paquete lo vio.

## El offset después de "no se sabe", igual en los tres consumers

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. Un punto de la revisión general, hecho antes. El de Python no hacía lo mismo que los otros dos en dos casos de la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md).

**El primer offset:** nunca se guardó nada, la primera parte termina en "no se sabe" y, cuando el consumer lee otra vez, la base de datos tiene exactamente el offset del primer record de esa parte. El de Python se detenía. Los de Go y Rattle siguen desde ahí. La frase del de Python se contradecía: `the offset is 5, and not from 5 to 8`.

**El responsable del proyecto decidió que los tres siguen.** Nada de la parte está guardado en ese momento, así que nada se pierde ni se repite. La decisión ahora lo dice, y nada más cambió en ella: un offset antes del primer record, o después del final de la parte, sigue deteniendo al consumer.

**El mismo offset, con otro último record.** Algo ya estaba guardado, un intento falla, y la base de datos tiene el mismo offset, pero no el mismo último record. El de Python también se detenía aquí, con una frase del mismo tipo: `the offset is 10, and not from 10 to 20`. Comparaba la fila entera, y la decisión 42 decide solo por el offset. Ahora hace lo mismo, y sigue.

**Lo que esto cuesta:** el de Python ya no nota ese cambio mientras se ejecuta. La [decisión 41](../adr/0041-the-consumer-recognizes-the-log.es-419.md) ya dice que el último record solo se compara cuando el programa inicia.

**Con un PostgreSQL real,** una prueba nueva hace fallar el primer intento y después pone el offset ahí. La parte entera se guarda, una sola vez. Con el código de antes, se detiene. Otra prueba tiene un rechazo de otro log en el mismo lugar: el consumer lo intenta una vez más y se detiene, y no sigue sin fin. Una tercera cambia el último record: la parte se guarda, una sola vez, y el último record pasa a ser el de la parte.

**Roto a propósito:** 8 cambios, como las dos reglas de antes, aceptar el offset antes del primero, o uno después del final de la parte. Las pruebas los vieron todos.

**No está aquí:** los de Go y Rattle tienen una prueba del primer caso en sus propias sesiones.

## El consumer en Rattle habla con PostgreSQL

26/12/2026, en el mini PC, con el compilador. La tercera parte del programa: lee dónde terminó la última parte, e intenta una vez guardar una parte. La [decisión 59](../adr/0059-the-eight-seconds-are-of-the-whole-try.es-419.md) tiene las reglas y lo que está demostrado. Los dos clientes no cambiaron.

**El contrato dice qué llamadas se hacen, y en qué orden.** Una parte solo se da por guardada después de una respuesta de PostgreSQL, a `COMMIT` o a la pregunta del offset. Sin conexión, nada se guarda antes de esa pregunta.

**Un script nuevo, `check_try.py`,** tiene 70 casos en 26 segundos, en ocho PostgreSQL reales, cuatro a la vez. Entre el programa y PostgreSQL hay un programa nuestro que pasa los bytes. Pierde o corta un `COMMIT`, retiene su respuesta, corta la conexión después de un número de bytes, o deja que todo llegue tarde. Dentro de PostgreSQL, unos bloqueos lo hacen esperar en la pregunta, en un comando o en `COMMIT`.

| Lo que se hizo | Lo que se vio |
|---|---|
| La conexión cortada en 77 puntos, cada uno después de un `COMMIT` sin respuesta | Todas las partes guardadas, una vez |
| Un `COMMIT` que espera más de 8 segundos, y un intento siguiente con un registro más | El primer `COMMIT` termina en el medio de la parte nueva, que sigue desde ahí |
| El login, la pregunta y un comando, todos lentos | 8 segundos en total, y no para cada uno |
| SIGTERM en el login y en la pregunta | Sale en menos de 1 segundo |
| SIGTERM en una transacción | La transacción termina, y queda guardada |
| SIGTERM justo después de un `COMMIT` sin respuesta | Sale en menos de 9 segundos |

**Un offset que ya es el del primer registro,** sin ningún offset antes de la parte, quiere decir que hay 0 registros guardados. Eso está demostrado, y se puso a prueba aquí: nada se da por guardado, y toda la parte sigue desde ese offset.

Roturas a propósito: 32 cambios, cada uno en una copia, y una copia sin cambios, que pasó.

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas lo vieron | Nadie lo vio |
|---|---|---|---|---|
| En el programa, donde hay demostración | 19 | 19 | 0 | 0 |
| En lo que la especificación deja afuera | 4 | 0 | 4 | 0 |
| También en la especificación | 9 | 4 | 5 | 0 |

- **La especificación deja afuera** qué columna es cuál, el `WHERE` de la pregunta, el nombre del usuario y la lista de comandos que la conexión prepara.
- **La demostración rechazó,** también con la especificación cambiada: una parte dada por guardada después de un `COMMIT` sin respuesta, o con 0 de sus registros guardados, una decisión con el offset que el programa recuerda y no con el que leyó, y una fila con un offset que no es el que sigue al del último registro.
- **Solo las pruebas lo vieron,** con la especificación cambiada: 8 segundos para cada paso, un límite de 9,5 segundos, un límite de tiempo que detiene al consumer, 0 filas que lo detienen, y un rechazo de otro log que se olvida.

**Uno de los 4 pasó todas las pruebas al principio:** una pregunta que lee el offset de cualquier tópico. La tabla de las pruebas solo tenía filas de uno. Ahora también tiene una fila de otro tópico, y una de otra partición.

**El cliente demostrado pasa la nueva verificación de las esperas.** Después de [ese cambio](#la-verificación-de-las-esperas-falló-otra-vez), `check_run.py` corrió una vez aquí con el cliente en Rattle, sin nada más corriendo: 45 de 45 casos, en 67 segundos. Ninguna espera fue rechazada, con un margen de 1 ms para cada una.

## La base de datos rechaza dos `offsets` que no se siguen

26/12/2026, en un contenedor en la nube con 4 núcleos y 15 GiB. La revisión general encontró que Python y Go podían dejar registros afuera en silencio, si una fila de `consumer_offsets` tenía un hueco entre sus dos `offsets`. El de Rattle se detiene. La [decisión 60](../adr/0060-the-two-offsets-follow-each-other.es-419.md) tiene el caso, y la tabla ahora rechaza una fila así, con la migration 0005.

**Una fila incorrecta que ya está ahí** hace fallar la migration. Una prueba vuelve a la migration 0004, escribe la fila y la ejecuta: falla, y la fila y la versión quedan como estaban.

**Muchas pruebas creaban esa fila sin necesidad.** Cambiaban solo `next_offset`, para mirar otro defecto. Ahora cambian los dos `offsets`, y cada una se probó contra el error para el que existe:

| La prueba | Lo que se rompió | Visto |
|---|---|---|
| Python, otra persona mueve el offset | Cualquier offset se acepta después de una falla | Sí |
| Python, un rechazo de otro log | El rechazo se olvida | Sí |
| Python, otro último registro | Queda el de antes | Sí |
| Go, la frase después de un offset dentro de la parte | La frase tiene el offset de adentro | Sí |
| Go, otra persona mueve el offset | Un offset antes de la parte se acepta | Sí |

`scripts/check_try.py` necesita la fila, para ver que el programa en Rattle se detiene. Quita la regla solo en la base de datos de ese grupo.

**Roto a propósito:** sin la migration, 11 pruebas fallan. Otras tres reglas, `>`, `>=` y una que no mira las filas que ya existen, también se vieron. El primer intento de la rotura sin la migration no valió: lo que falló fue la preparación de las pruebas, y no una prueba.

**Las pruebas enteras del programa en Python** se ejecutaron con la regla, lo que la revisión no había terminado: 93 de 93. `compare_consumers.py` con Python y Go dio igual.

**Todavía sin probar:** `check_try.py` con el programa demostrado. Solo la máquina con el compilador puede hacerlo.

## El producer verifica su configuración

El producer aceptaba cualquier tópico y cualquier puerto. Un valor incorrecto solo aparecía después, como error de la biblioteca de Kafka, con los feeds ya leídos. El puerto 70000 hasta se convertía en el puerto 4464, sin aviso. Ahora `produce` y `show-messages` verifican los dos primero, con las reglas, el orden y las frases del consumer.

- **Un solo lugar:** `tremor_producer/settings.py` tiene las reglas, y el consumer en Python también las usa.
- **El tópico se leía cuando se importaba el módulo.** Ahora el programa lee el tópico cuando empieza, y lo entrega a quien publica.
- **El código de salida:** 0 sin `--once`, como en los consumers, para que Docker no inicie el programa de nuevo. Con `--once`, y en `show-messages`, 1.
- **La contraseña y el puerto de PostgreSQL** no son del producer. Un caso de `testdata/settings-v1.json` en el que solo una de ellas es incorrecta es bueno para él.

Las pruebas pasan 65 de los 66 casos de ese archivo por el producer. En el otro todo es incorrecto, y la frase es la de la contraseña. Las pruebas ven que, con un valor incorrecto, no se lee ningún feed y no se crea ningún cliente de Kafka. Los comandos reales también se ejecutaron con valores incorrectos: una línea, sin la pila de llamadas y sin el valor.

**Roto a propósito:** 24 veces, en las reglas, en su orden, en la frase, en los códigos de salida y en lo que viene primero. Las pruebas las vieron todas.

**La revisión encontró una que no veían.** Con `earthquakes` fijo en quien publica, o en lo que lee `show-messages`, las pruebas pasaban: solo veían el nombre entregado. Ahora una prueba usa un Kafka real con un tópico de otro nombre. `produce --once` publica en él, `show-messages` lee de él, y `earthquakes` sigue vacío. Si se rompe cualquiera de los dos, la prueba falla.

## El servidor de la verificación del sitio sigue vivo después de un error

En una máquina en la que el navegador no abría, `test_a_full_pipe_waits_for_nobody`, que no tiene nada que ver con el sitio, falló junto con las cinco pruebas del navegador. Sola, pasaba.

**La causa:** `serve`, en `scripts/check_site.py`, solo detenía su servidor si nada se rompía. Después de un error, su hilo seguía vigilando el número de un socket ya cerrado. Linux da ese número al próximo archivo que se abre. Cuando era el pipe de la otra prueba, el hilo lo mantenía abierto, y una escritura sin lector funcionaba.

Depende del número, y por eso solo ocurre a veces. Con el número forzado, la escritura funcionó 3 veces de 3, y ninguna con el servidor detenido. Ahora se detiene en todos los casos, con un `finally`, y una prueba ve que no queda ningún hilo. **Roto a propósito:** sin el `finally`, esa prueba falla.

## El programa del consumer en Rattle

26/12/2026, en la mini PC, con el compilador. La cuarta parte une las piezas: la configuración, la primera lectura, las partes de cada entrega, el log y las señales. La [decisión 61](../adr/0061-what-the-program-carries-to-the-next-part.es-419.md) tiene las reglas y lo que está demostrado. Lo que ya estaba aprobado no cambió.

**La demostración une los extremos** que la [decisión 57](../adr/0057-the-database-and-the-client-have-two-offsets.es-419.md) dejó abiertos. El offset que decide es el que se leyó, y el cliente de Kafka oye lo que `saved_up_to` da, y nada más.

**Una prueba encontró un error que la demostración había aceptado.** Entre dos partes, el programa buscaba una señal con una espera que ya había terminado, y esa espera volvía antes de preguntarle a Linux. Por eso, un SIGTERM solo se veía después de toda la entrega, o en la espera siguiente. El contrato no decía nada de eso. Ahora el programa le pregunta directamente a Linux, y el contrato dice que no hay otra parte sin esa pregunta.

**La revisión encontró un hueco del mismo tipo.** El cliente llama a `save` una vez por cada entrega, y el contrato de `save` no dice nada de nuestra conexión ni de nuestro offset. Por eso, la demostración seguía el offset dentro de una entrega, pero no de una entrega a la siguiente. Tres programas rotos ahí pasaron la demostración y todas las pruebas: uno que olvida el offset entre dos entregas, uno que lo olvida cuando escribe el log, y uno que empieza con el equivocado. Ahora el trabajo está en funciones nuestras, con contratos que tienen los dos, y la demostración rechaza los tres. El contrato nuevo también dice qué registro cuenta como ya guardado, lo que antes solo veían las pruebas.

**Un script nuevo, `check_consumer.py`,** inicia el programa con un Kafka y siete servidores de PostgreSQL propios: 44 casos, en unos 40 segundos.

| Lo que se hizo | Lo que se vio |
|---|---|
| Una entrega solo con el registro ya conocido | No se escribe nada, y el registro siguiente se guarda |
| El registro conocido y uno nuevo juntos | Solo se guarda el nuevo |
| Otro registro en el lugar del último | Se detiene, y no se escribe nada |
| Una versión desconocida en el primer registro de todos | Se detiene, y no se escribe nada |
| SIGTERM durante la lectura del offset, y justo antes | Sale en menos de 10 segundos, y no dice que va a intentar otra vez |
| SIGTERM en la primera parte de 1.500 registros | Esa parte termina con 1.000 registros, y el resto queda para el programa siguiente |
| La conexión perdida, al comienzo y en cada `COMMIT` | Cada espera del log es el tiempo hasta la conexión siguiente, con un margen de 0,5 s |

**Desde SIGTERM hasta salir,** en 10 rondas de los casos, 90 salidas en total, con cinco grupos a la vez y sin nada más en ejecución:

| Cuándo llegó SIGTERM | Salidas | La más larga |
|---|---|---|
| Justo después de un `COMMIT` sin respuesta, antes de leer el offset | 10 | 8,006 s |
| En una parte que espera un bloqueo, que la prueba suelta después de 0,3 s | 10 | 0,614 s |
| Durante la lectura del offset | 10 | 0,001 s |
| En cualquier otra espera, también sin Kafka | 60 | 0,001 s |

La primera es el límite de 8 segundos del intento, y `docker stop` espera 10.

**Los tres consumers dejan lo mismo,** en `compare_consumers.py`, con los ejemplos y terremotos reales, y con una versión desconocida.

**Para la regla de la [decisión 60](../adr/0060-the-two-offsets-follow-each-other.es-419.md)** faltaba una verificación, que solo esta máquina puede hacer: `check_try.py` con el programa demostrado. Se ejecutó con la migration 0005: 70 de 70 casos, en 26 segundos.

Roturas a propósito: 38 cambios, cada uno en una copia, y una copia sin cambios, que pasó. Después del cambio del contrato, todos se ejecutaron otra vez.

| Dónde estaba el error | Cuántos | La demostración rechazó | Solo las pruebas vieron | Nadie vio |
|---|---|---|---|---|
| En el camino del offset, en el registro conocido y en la pregunta sobre las señales | 24 | 24 | 0 | 0 |
| En lo que la especificación deja afuera | 11 | 0 | 11 | 0 |
| En las tres líneas que los contratos no alcanzan | 3 | 0 | 3 | 0 |

- **La demostración rechazó,** por ejemplo: el offset de antes que queda después de una parte guardada, toda la entrega dada por guardada, "no se sabe" tratado como guardado, y una pregunta sobre las señales que pide otra cosa.
- **La especificación deja afuera** las líneas del log, las esperas del comienzo y el final del programa. Una especificación de eso repetiría el código.
- **Uno de los 24 pasó todas las pruebas al principio,** y también la demostración, antes del contrato nuevo: toda la primera entrega tratada como conocida, lo que pierde los registros nuevos. El caso con el registro conocido y uno nuevo juntos existe por eso.
- **Tres líneas quedan fuera del alcance de los contratos:** donde `save` y `report` llaman a nuestras funciones, y donde el programa pasa lo que leyó al comienzo. Al principio, nadie veía un programa que olvida el offset ahí. No pierde nada: el comando del offset cambia 0 filas, la transacción se deshace, y el programa abre otra conexión, lee el offset y guarda la parte, con el mismo log. Por eso, una prueba nueva cuenta las conexiones: sin fallas, hay solo una, para todo. Ve el error en cada una de las tres líneas.
- **Dos de los 11** solo los ven las pruebas del paquete: la cuenta de una parte que se guardó hasta la mitad. Ese caso con servidores reales queda para la parte siguiente.
- **Otros dos no cuentan.** También cambiaban la especificación, y la demostración se detuvo solo porque sus pasos no encajaban. El que quita la pregunta sobre las señales es el error de arriba, que la demostración sí había aceptado.

**`test_check_kafka.py` falló una vez,** cuando `check_consumer.py` se ejecutaba al lado. Al final, le pedía a Docker cualquier contenedor con `tremor-check-kafka` en el nombre, para ver que no quedara nada, y encontró el Kafka de la otra verificación. Las dos usan la misma función para dar el nombre. Ahora solo busca el número de su propio proceso, que está en el nombre. En el CI, la prueba nueva lo habría hecho fallar de la misma manera.

**En el CI,** que no tiene el compilador, el consumer en Python toma el lugar del de Rattle en tres de los siete grupos. Un programa incorrecto pasa por todos, y cada uno lo ve.

## Fallas y velocidad, con el programa en Rattle

2026-12-27, en la mini PC. Esta es la última parte del programa. Ningún código en `rattle/` cambió, y ninguna especificación.

**Un script nuevo, `check_outages.py`,** mata el programa de verdad, un Kafka real y un PostgreSQL real. Son seis grupos, cada uno con sus propios servidores, y todos se ejecutan en paralelo: 107 casos, en cerca de un minuto. En cada grupo, todas las columnas de todas las tablas se comparan con un modelo, también los registros rechazados y el offset.

| Grupo | Qué pasa | Qué se vio |
|---|---|---|
| El programa muere | `SIGKILL`, 20 veces, en una carga de 40.000 registros con un tercio rechazado | 10 muertes con filas escritas y sin `COMMIT`, por lo que PostgreSQL dice de cada transacción, y 10 después de que el offset avanzó. 11 vinieron después de un registro sin hora, y el programa siguiente lo reconoció. Quedaron 25.000 registros después de la última muerte |
| Un `COMMIT` que termina tarde | El programa muere mientras su `COMMIT` espera, y llegan más registros | El programa siguiente encuentra 600 de sus 1.000 registros ya guardados, y sigue desde ahí |
| PostgreSQL se cae | `docker stop` y `docker kill`, en una transacción con filas escritas | El mismo proceso guarda el resto, y lo que llegó después. 2 líneas de log en cada caída |
| PostgreSQL se congela | `docker pause`, por más tiempo que dos intentos de 8 segundos | Lo mismo, con 2 líneas |
| Kafka se cae | `docker stop` y `docker kill`, con más para leer | Lo mismo, con 3 líneas |
| Kafka se congela | `docker pause`, hasta que se acaba el tiempo del pedido | Lo mismo, con 1 línea |

**SIGTERM durante una caída** siempre terminó con el código 0. El más lento fue con PostgreSQL congelado en medio de una transacción: de 7,8 a 7,9 segundos en 5 salidas, una en cada ejecución, ya que la transacción tiene sus 8 segundos para terminar. El límite son los 10 segundos de `docker stop`. En las otras 29 salidas, como máximo 0,3 segundos.

**El log de una caída,** con `docker kill` en Kafka:

```text
2026-12-27T13:41:12.882Z INFO batch saved: 1000 records, next offset 25600, 256 ms
2026-12-27T13:41:13.135Z INFO batch saved: 1000 records, next offset 26600, 251 ms
2026-12-27T13:41:13.135Z WARNING Kafka: request 1 broke: the other side closed the connection
2026-12-27T13:41:13.235Z WARNING Kafka: it did not connect: error 111 of Linux
2026-12-27T13:41:13.436Z WARNING Kafka: request 18 broke: error 104 of Linux
2026-12-27T13:41:29.838Z INFO batch saved: 1000 records, next offset 27600, 369 ms
```

Y con `docker stop` en PostgreSQL:

```text
2026-12-27T13:40:55.941Z INFO batch saved: 1000 records, next offset 1000, 331 ms
2026-12-27T13:40:56.193Z WARNING trying again in 1 s: PostgreSQL 57P01: it was told to stop
2026-12-27T13:40:57.194Z WARNING trying again in 2 s: PostgreSQL connection: error 111 of Linux
2026-12-27T13:40:59.615Z INFO batch saved: 1000 records, next offset 2000, 416 ms
```

El cliente espera como máximo unos 5 segundos entre dos intentos, así que al menos 11 de los 16 segundos de la primera son Kafka que se inicia otra vez después de una muerte súbita.

**El `COMMIT` atrasado** es el caso que la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) solo tenía por la lectura de las reglas. Las líneas son las que promete la [página del consumer](../consumer.es-419.md): una por cada registro rechazado de la parte entera, y un `batch saved` con 1.000, que cuenta también los 600 que el primer programa había guardado.

**El `WHERE` del offset, quitado a propósito:** en este caso, ni las tablas ni el log mostraron el error, con registros rechazados o sin ninguno. El programa nuevo espera las filas del viejo, escribe los mismos eventos, lo que no cambia nada, y dice lo mismo. La única señal fue el número de conexiones: con el `WHERE` hay una segunda, para leer el offset otra vez. Por eso, el caso cuenta las conexiones. El `WHERE` sirve para otra cosa: alguien que mueve el offset. Sin el `WHERE`, `check_try.py` vio 4 casos incorrectos de sus 70: el programa escribió su offset encima del otro, y dijo que la parte estaba guardada.

### Velocidad

`measure_consumer.py` ejecuta el programa solo, sin nada más en marcha. El tópico ya está lleno, y cada ronda tiene un PostgreSQL vacío propio, con la configuración del proyecto. La mini PC tiene un Ryzen 5 7430U con 12 hilos y 61 GiB de memoria, y todo está en la misma máquina.

**La carga** repite los 1.854 mensajes de una semana, cada vez con IDs nuevos. Una semana tiene 137 mensajes con otro ID, y ninguno de ellos es de otro evento de la misma semana. Entonces una parte de la carga es inventada:

| | En 64 partes | En 300 partes |
|---|---|---|
| Registros | 64.001 | 300.000 |
| Eventos de la semana, con un ID nuevo | 55.782 | 261.000 |
| De ellos, con otro ID real | 4.117 | 19.282 |
| De ellos, con otro ID inventado | 25.938 | 121.351 |
| Eventos que cambian de ID, y llenan `superseded_by` (inventados) | 5.479 | 26.000 |
| Versiones nuevas de eventos ya guardados (inventadas) | 2.740 | 13.000 |

**Eventos por segundo,** desde el inicio del programa hasta el último `COMMIT`. La cuenta incluye la apertura de las conexiones y la primera lectura, que tomaron 0,05 segundos o menos. **La carga no es real:** casi todos los otros IDs, y todos los cambios de ID y versiones nuevas, son inventados, como dice la tabla de arriba:

| Ronda | Registros | Segundos | Por segundo |
|---|---|---|---|
| 1 | 64.001 | 24,76 | 2.585 |
| 2 | 64.001 | 24,80 | 2.581 |
| 3 | 64.001 | 24,94 | 2.566 |
| 4 | 300.000 | 132,53 | 2.264 |

**Corregido después: las rondas 1 a 3 tienen un error de la medición.** Su tiempo incluye 5 segundos en los que el programa solo esperó. Sin ellos, son cerca de 3.200 por segundo. Kafka responde cuando hay 1 MiB para leer, o después de 5 segundos ([decisión 19](../adr/0019-checkpoints-that-kafka-waits-for.es-419.md)), y los últimos 7.001 registros de esta carga tienen 1.027.449 bytes, un poco menos. El programa hace lo que debe, y la ronda 4 no tiene esa espera. El error se encontró cuando [se midieron los tres consumers](#el-escalón-en-los-tres-consumers): 64 partes de unos 280 ms son 18 segundos, y la ronda tomó 23. Las horas del log mostraron entonces 5,006 segundos sin nada entre dos partes, siempre en el mismo lugar.

**Lo que quedó afuera:** el producer, una red entre máquinas, un límite de procesador o de memoria para el programa, y los registros rechazados. Python y Go se midieron [después](#el-escalón-en-los-tres-consumers).

**La ronda larga,** cada 50 partes:

| Partes | Mediana de una parte | Memoria | Pico hasta ahí |
|---|---|---|---|
| 1 a 50 | 279 ms | 24.748 KiB | 24.748 KiB |
| 51 a 100 | 481 ms | 27.756 KiB | 27.756 KiB |
| 101 a 150 | 487 ms | 27.856 KiB | 27.856 KiB |
| 151 a 200 | 484 ms | 27.860 KiB | 27.860 KiB |
| 201 a 250 | 488 ms | 27.912 KiB | 27.912 KiB |
| 251 a 300 | 489 ms | 27.920 KiB | 27.920 KiB |

**La memoria todavía sube, un poco.** Después de la primera parte, el pico subió 15 veces: de 19.616 a 27.756 KiB hasta la parte 87, y 164 KiB más en las 200 partes después de la parte 100.

**Una parte no se vuelve más lenta con la tabla, pero hay un escalón.** PostgreSQL leyó 3,43 filas por registro, con 64 partes y con 300. Pero en todas las rondas, cerca de la parte 57, una parte pasó de unos 280 a unos 500 ms de una vez, y se quedó ahí.

**La causa** está en PostgreSQL, y cinco rondas de 64 partes, una a la vez, lo mostraron:

| Qué cambió | Qué pasó |
|---|---|
| Nada | El escalón vino menos de 2 segundos después de que PostgreSQL analizó las tablas por su cuenta |
| Sin análisis automático | Ningún escalón |
| Lo mismo, y un `ANALYZE` en la parte 15 | El escalón vino justo después |
| Solo planes generales, `plan_cache_mode = force_generic_plan` | Ningún escalón, tampoco después del análisis automático |
| Solo planes para cada llamada | Lento desde la primera parte |

Después del análisis, PostgreSQL cree que vale la pena un plan nuevo para cada llamada del comando de los IDs. Hizo 24.090 planes en 24.355 llamadas, lo que tomó 3,6 segundos, más que los 1,4 segundos de su ejecución. Los otros dos comandos se quedaron con el plan general. No se lee ninguna fila más, por eso la [decisión 48](../adr/0048-how-python-sees-time-and-errors.es-419.md) no lo ve.

**`force_generic_plan` fue solo un experimento,** en una ronda de 64 partes, que empezó con las tablas vacías, como todas las otras. No se midió con tablas ya llenas cuando el programa se inicia, ni en una ronda más larga. Todo eso vino [después](#el-escalón-en-los-tres-consumers), con los tres consumers.

### Roturas a propósito

| Dónde estaba el error | Cuántas | La demostración rechazó | Las verificaciones nuevas vieron | Nadie vio |
|---|---|---|---|---|
| En copias del programa en Rattle | 14 | 3 | 11 | 0 |
| En el consumer en Python, por fuera, para lo que la demostración en Rattle no deja construir | 2 | | 2 | 0 |

- **La demostración rechazó** un intento de 12 segundos, una sesión que puede leer tablas enteras, y un programa que empieza después del último registro, y no en él.
- **Dos errores se escaparon al principio,** y la verificación cambió. Un log con una línea por cada intento de Kafka pasaba, porque se aceptaban hasta 8 líneas: ahora, una línea no puede repetirse en 30 segundos. Y un registro sin hora, guardado con la hora 0, dejaba la verificación esperando un programa que ya se había detenido.
- **Dos de las 11 solo se ven por el número de conexiones:** el `WHERE` del offset, y el primer offset de todos, escrito encima del que ya está.

### Sin verificar

- **Las subidas pequeñas de la memoria:** causa no conocida.
- **Más de 300 partes,** para la memoria y para el tiempo de una parte.
- **Un log que repite líneas con Kafka congelado:** hay un solo intento antes de que vuelva. El mismo error se ve cuando Kafka se detiene o muere.
- **El escalón del tiempo en Python y en Go:** medido [después](#el-escalón-en-los-tres-consumers).

**En el CI,** que no tiene el compilador, el consumer en Python pasa por las muertes del programa y por las caídas de PostgreSQL. El `COMMIT` atrasado y los dos grupos de Kafka miran lo que es solo del consumer en Rattle, y el PostgreSQL congelado tarda demasiado. Un programa incorrecto pasa por los seis, y cada uno lo ve. `measure_consumer.py` se ejecuta ahí con 3 partes, para verificar las cuentas y no la velocidad.

**El job de las pruebas se dividió.** Con las dos pruebas nuevas en el job `test`, tomó 8 min 54 s, con un límite de 10. En las ejecuciones antes de este pull request, tomó de 5 min 44 s a 7 min 42 s. Ahora tienen un job propio, `outages`, en otra máquina:

| Job | Antes de la división | Después |
|---|---|---|
| `test` | 8 min 54 s | 7 min 19 s |
| `outages` | | 1 min 59 s |

Es una ejecución de cada uno, y el tiempo cambia de una a otra. La parte más lenta de `test` tiene las mismas 809 pruebas en las dos: tomó 8 min 34 s con las pruebas nuevas al lado, y 7 min 2 s sin ellas. La causa probable es que compiten por el procesador. Las dos pruebas nuevas pasan la mayor parte del tiempo esperando, así que se ejecutan en paralelo.

**Ningún archivo queda sin cobertura.** El job `test` deja `check_outages.py` y `measure_consumer.py` afuera de su cuenta, y `outages` pide 95% de cada uno: tienen 96,46% y 98,89%. En una computadora, `uv run pytest --cov` sigue contando todo junto.

## El escalón en los tres consumers

**Los tres tienen el escalón.** Por eso, `tremor_consumer` ahora usa siempre planes generales, por una línea en `create-users.sql` ([decisión 62](../adr/0062-general-plans-for-the-consumers.es-419.md)). Es para la comparación de la Fase 7, y no para el uso real. No cambió ningún programa, migration ni especificación.

Fueron 54 rondas en la mini PC, un programa a la vez y sin nada más en marcha: tres de cada caso, cambiando el orden de los programas. "Como antes" es sin la configuración, y "generales" es con ella, puesta desde afuera. Los registros por segundo son la mediana de tres rondas:

| Carga | Planes | Rattle | Python | Go |
|---|---|---|---|---|
| 300.000 registros, tablas vacías | Como antes | 2.279 | 2.304 | 2.393 |
| 300.000 registros, tablas vacías | Generales | 3.462 | 3.380 | 3.651 |
| 64.001 registros, con 300.000 ya guardados | Como antes | 2.017 | 1.914 | 2.079 |
| 64.001 registros, con 300.000 ya guardados | Generales | 3.475 | 3.307 | 3.661 |
| 64.001 registros, tablas vacías | Como antes | 2.582 | 3.354 | 3.670 |
| 64.001 registros, tablas vacías | Generales | 2.797 | 3.396 | 3.564 |

- **Lo que quita el escalón:** de 32% a 34% en la carga larga, y 42% o 43% con las tablas llenas, donde una parte ya empieza lenta.
- **Una parte en la carga larga, como antes:** de 275 a 484 ms en Rattle, de 248 a 463 en Python y de 269 a 463 en Go. Son las medianas de las 10 primeras y de las 10 últimas partes. Con planes generales, todas quedan entre 246 y 292 ms.
- **Las filas leídas** fueron 3,43 por registro en las 54 rondas. Las tablas tenían las cuentas correctas al final, y los tres programas dejaron el mismo contenido.
- **La carga corta dice poco.** Python y Go terminan antes de que venga el escalón, y el programa en Rattle tiene en ella los 5 segundos de espera. La causa probable de no ver esa espera en Python y Go es que piden los próximos registros mientras guardan.

**Las tres bibliotecas preparan el comando de los IDs.** Una ronda de cada caso, con un `ANALYZE` en el medio, lo mostró con `pg_stat_statements`. Después del `ANALYZE`, PostgreSQL hizo un plan nuevo en cerca del 98% de las llamadas. Con planes generales, hizo 2 en unas 11.700 llamadas.

**Causa no conocida:** en una de las tres rondas largas de Rattle con planes generales, 10 partes tomaron de 457 a 1.416 ms. Terminó en 91,6 segundos, y las otras dos en 85,5 y 86,6.

**Las mediciones están en el repositorio:** el [log de cada ronda](../../measurements/phase-5/plan-step/logs), lo que se imprimió en la [primera](../../measurements/phase-5/plan-step/rounds-1.log) y en la [segunda](../../measurements/phase-5/plan-step/rounds-2.log) serie, los [números en bruto](../../measurements/phase-5/plan-step/rounds.jsonl) y los [planes](../../measurements/phase-5/plan-step/prepared.log). En ellos, `as it is` es lo que este texto llama "como antes". `long` es la carga de 300.000 registros, `full` la que empieza con tablas llenas, y `empty` la corta.

**Para repetirlas,** `measure_consumer.py` acepta cualquiera de los tres programas: el de Rattle, `.venv/bin/consume`, o el que crea `go build ./cmd/consume`. Ahora usa planes generales. Para medir como antes, quita la línea de `create-users.sql` en una copia del proyecto. **Tres cosas todavía no se pueden repetir solo con lo que está en el repositorio:** las rondas con tablas llenas, el cambio del orden y la cuenta de los planes. Sus scripts vienen con el ensayo de la Fase 7.

**Sin verificar:** una carga solo de terremotos reales, más de 364.001 registros, los contenedores con 2 procesadores de la Fase 7, y planes generales para otros comandos.

## El ensayo usa el catálogo completo

27/12/2026, en la sesión de planificación, en un contenedor en la nube. El mantenedor cambió la idea del [ensayo de la Fase 7](../plan.es-419.md#un-ensayo-de-la-fase-7) antes de que existiera código para él.

**Lo que estaba mal en el plan:** pedía "una parte" del catálogo del USGS, y no decía cuánto. La sesión de planificación propuso 300.000 eventos, y una parte pequeña con versiones nuevas. El mantenedor rechazó las dos cosas. Un ensayo con una parte dice poco de cuánto tarda el todo, y la Fase 7 no va a leer cambios recientes. Entonces el ensayo usa todo, hasta un final que es el mismo para los tres, una imagen a la vez y sin nada más en marcha. Sus tiempos dicen después si la Fase 7 necesita un corte.

**El tamaño:** entre 4 y 5 millones de eventos. Es una estimación, a partir del conteo de algunos años: 60.557 en 1990, 129.529 en 2008, 189.121 en 2019 y 140.723 en 2025. La pregunta sobre el catálogo completo falló, con el error 503, y nadie insistió. A unos 3.400 por segundo, cada consumer tardaría de 20 a 25 minutos. No se midió nada por encima de 364.001 registros.

**Los eventos antiguos se leen.** Seis muestras del catálogo, con 5.512 eventos, pasaron por el lector del producer y por el validador en Python. Ninguno estaba mal formado, tampoco los de antes de 1970, que tienen la hora negativa:

| Muestra | Eventos | Rechazados |
|---|---|---|
| 1906 – 1911 | 512 | 144 |
| 1965 | 1.000 | 31 |
| 1985 | 1.000 | 207 |
| 2003 | 1.000 | 20 |
| 2019 | 1.000 | 1 |
| 2025 | 1.000 | 0 |

- **Los motivos:** 264 sin magnitud, 138 sin profundidad, y 1 con la magnitud fuera del intervalo. Los antiguos se rechazan más, así que el ensayo también va a usar la tabla de los rechazados mucho más que el feed.
- **Ningún ID vino dos veces,** y cerca de 1 evento de cada 10 tiene otro ID.
- **Sin verificar:** el catálogo completo, y estas muestras en Go y en Rattle.

**Los límites se quedan:** 2 CPU y como máximo 16 GiB de memoria para cada imagen, como dice el plan. Lo que pide el mantenedor es que ningún consumer compita con otro: hay un producer y una partición, y los tres nunca se ejecutan al mismo tiempo.

## Por qué se detiene el consumer en Rattle

27/12/2026, en el mini PC. Las frases con que el programa se detiene estaban en `docs/consumer.md`, pero ninguna prueba del programa de verdad había visto algunas de ellas. Un script nuevo, `check_stops.py`, ahora las ve: 65 casos, en cerca de 80 segundos. Son ocho grupos al mismo tiempo, cada uno con un Kafka y un PostgreSQL propios. No se encontró ningún defecto en el programa.

**Lo que ahora se prueba, con servidores reales:**

| Qué | Lo que se vio |
|---|---|
| Offset fuera del log | Se detiene con la frase correcta si se borró el comienzo del log, y si el log es más corto que lo que se guardó |
| Más corto por exactamente un record | Para Kafka eso no es un error, así que espera. Se detiene cuando llega otro record |
| Otro log con el mismo nombre, y ningún offset guardado | Se detiene en los `records` rechazados que ya están allí |
| Tópico que no existe | Se detiene después de un minuto, y no crea el tópico |
| Dos programas juntos | Uno queda detenido con un record en la mano, y el otro guarda ese record. Cuando el primero despierta, se detiene y no escribe nada, y el otro sigue |
| Fila del offset borrada | Se detiene, y la frase dice `missing` |
| Sin permiso, y tabla que falta | `42501` y `42P01`: se detiene y no guarda nada. Cuando todo vuelve a la normalidad, el siguiente guarda todo |
| Contraseña incorrecta | Una entrada en el log de PostgreSQL, también 3 segundos después ([ADR 44](../adr/0044-when-docker-starts-it-again.es-419.md)) |
| Transacción cancelada | Sus `records` se guardan ([ADR 27](../adr/0027-records-of-aborted-transactions-come-too.es-419.md)) |
| Un log que nadie lee | 10.000 `records`, dos veces con el pipe lleno. Las líneas que salieron y las que dice que se perdieron dan 6.679, el total correcto, y no se pierde ningún record |
| PostgreSQL ausente al comienzo | Espera 1, 2, 4, 8, 16, 30 y 30 segundos, en el log y en el reloj |
| Kafka ausente por mucho tiempo | El mismo aviso sale de nuevo después de 30 segundos, y no antes |
| SIGINT | Sale como con SIGTERM |

**El log no tiene secretos.** Cada programa que estos scripts inician se revisa cuando termina, no solo los de este script. Si su log tiene una contraseña, o una palabra marcada que está en los mensajes, el script falla. En la prueba del log lleno, esa palabra está en mensajes rechazados: en la clave de algunos, y dentro de otros que terminan demasiado pronto.

**Un error de la verificación, no del programa.** En la primera ejecución, el log de la contraseña incorrecta vino vacío. La verificación leía el log apenas terminaba el programa, antes de que llegara la última línea. Ahora espera el final del log.

**Vistos fallando:** 19 consumers incorrectos, cada uno con un error, pasaron por el grupo que tiene que ver ese error, y todos fueron vistos. Uno más ni siquiera compiló: comenzaba en el offset siguiente, sin mirar el último record, y la demostración lo rechazó. No todos los casos se rompieron a propósito. Dos que no: que nadie crea el tópico, y que nada se guarda sin permiso.

**En el CI,** el consumer en Python pasa por tres grupos: el tópico que no existe, el log lleno y la transacción cancelada. Los otros miran frases que son solo del consumer en Rattle, o miden esperas. Un programa incorrecto pasa por los ocho. Esas pruebas están en el job `outages`.

**No probado con el programa:** una cuota y un lote comprimido. Solo el lector, que es una parte de él, se probó con los dos, con `check_kafka.py`.

**Sigue sin prueba:**

- Que Docker inicie el programa de nuevo: todavía no hay imagen.
- El catálogo completo con 2 procesadores: eso es el ensayo.
- Que Kafka envíe un record de antes del offset, o una lista sin ningún broker. Un Kafka real nunca hizo eso aquí. La lista vacía se probó con uno falso.
- Una falla del reloj, o del registro de las señales: no se encontró una forma simple de provocarla.
- Un corte de energía, o días de trabajo sin parar.
- Un log cambiado mientras el programa se ejecuta solo aparece en el próximo comienzo, como acepta la [ADR 41](../adr/0041-the-consumer-recognizes-the-log.es-419.md).

**Solo demostrado, y nunca visto con un servidor real:**

- Ninguna suma de un offset o de un tiempo pasa del límite, también con los valores más grandes.
- El código nunca entra en pánico, sin importar lo que llegue. Las pruebas solo muestran las entradas que intentaron.
- Si el reloj falla en medio de un intento, este termina sin decir que guardó.

## Un archivo de Rattle con los comentarios de Python

27/12/2026, en el mini PC. El responsable del proyecto quiere los comentarios de Rattle con el formato de los de Python: `Args:`, `Returns:` y `Raises:`, en bloques. Lo que no tiene un nombre así en Python recibe su propio bloque, como `System calls:`. Por ahora solo cambió `rattle/tremor_kafka/client/src/connection.rt`, como ejemplo. El [plan](../plan.es-419.md) deja los otros archivos para la revisión general.

- **El formateador mantiene los bloques.** `rattle_format` terminó sin error y no cambió nada en el archivo. Corrigió una copia con una línea fuera de lugar, así que sí mira el archivo.
- **Una frase decía más de lo que está demostrado,** también antes del cambio: que después de cualquier error de `connect` el socket se cierra. Si Linux no da un socket, no hay nada que cerrar, y la especificación lo dice. Ahora el comentario también lo dice.
- **Solo cambiaron comentarios.** El código, los contratos y las demostraciones son los mismos.

## El consumer en Python avisa que el tópico no existe

27/12/2026. La última comparación de los tres consumers encontró una diferencia. Con un tópico que no existe, `docs/consumer.md` pide la línea `WARNING Kafka: WHY` una vez por caída, y de nuevo cada 30 segundos. El consumer en Python esperaba sus 60 segundos sin ninguna línea, y solo entonces decía por qué se detuvo.

- **La causa:** `judge`, en `reader.py`, solo marcaba la hora en los errores de tópico ausente, y no los avisaba.
- **Por qué la prueba no lo vio:** el grupo `no_topic` de `check_stops.py` descartaba toda línea que empieza con `WARNING Kafka: `, porque ahí cada consumer tiene sus palabras. Así, ninguna línea valía tanto como las correctas.
- **Qué cambió en el programa:** esos errores salen por la regla de los otros. Los 60 segundos y la frase final son los mismos.
- **Qué cambió en la verificación:** exige una línea al comienzo, otra después de 30 segundos, y ninguna antes de eso. Las palabras son libres. Una tercera puede venir junto con la parada, después de 60 segundos: es lo que ocurre en Python y en Go.

**Otra cosa que vio la verificación nueva.** Preguntarle a Kafka y leer de él dan dos códigos diferentes para el mismo tópico ausente. Con un aviso para cada código, salían dos líneas casi juntas. Ahora esos códigos cuentan como un solo tipo de error.

**Visto fallar:** el grupo `no_topic` con el código antiguo, 4 de 6 casos correctos, y con el nuevo, 6 de 6. Otras cuatro copias incorrectas también se vieron: un aviso para cada código, uno en cada pregunta, uno solo, y uno cada 20 segundos. El programa en Go pasa sin ningún cambio.

**Sin verificar:** el programa en Rattle con la verificación nueva. Solo la máquina que tiene el compilador puede hacerlo.

## La comparación final de los tres consumers

27/12/2026, en el mini PC. Rattle, Python y Go leyeron los mismos tópicos, uno a la vez y nunca juntos. Esto verifica que dejan el mismo resultado, y no dice nada de la velocidad. Fueron dos rondas, porque la primera encontró una diferencia.

| | Primera ronda | Segunda ronda |
|---|---|---|
| `main`, en el commit | `2973683` | `35bfe91` |
| `compare_consumers.py`, en tres órdenes | 30 comparaciones, todas iguales | 30 comparaciones, todas iguales |
| `no_topic`, `full_log` y `cancelled`, con Python | 19 de 19 | 21 de 21 |
| Los mismos, con Go | 19 de 19 | 21 de 21 |
| Los mismos, con Rattle | no se ejecutó | 21 de 21 |

- **Los tres órdenes:** cada consumer fue el primero una vez. Los programas en Go y en Rattle se compilaron a partir del commit de la ronda.
- **Lo que se compara:** todas las columnas de todas las tablas, menos los horarios en que se guardó, las líneas de los `records` rechazados, la cuenta de los `records`, la última línea y el código de salida. Son dos tópicos: los ejemplos con una semana de terremotos reales, y uno con un mensaje de versión desconocida.
- **La diferencia de la primera ronda:** el consumer en Python no avisaba mientras faltaba el tópico. La verificación no lo vio, porque descartaba esas líneas: se vio al leer los logs. La [corrección](#el-consumer-en-python-avisa-que-el-tópico-no-existe) llegó antes de la segunda ronda, y la verificación tiene dos casos más desde entonces.
- **En la segunda ronda,** los tres avisaron enseguida y de nuevo después de 30 segundos. Python y Go también avisaron al detenerse, lo que está permitido. Así, el programa en Rattle, que aquella corrección había dejado sin verificar, también pasa.
- **Las líneas perdidas:** con el log lleno, la suma fue 6.679 en los tres.

**Qué prueba cubre cada caso.** Los casos son los de [por qué se detiene el consumer en Rattle](#por-qué-se-detiene-el-consumer-en-rattle), y el H, que quedó afuera allí. Las letras vienen de la pull request 104. La tabla viene de leer las pruebas en el segundo commit. Los nombres sin otro lugar son grupos de `check_stops.py`, o pruebas del consumer de esa columna.

- **(parte):** solo una parte del programa, como el lector o el código que guarda.
- **(a mano):** ejecutado a mano en esta comparación, y no en el CI.
- El CI no tiene el compilador de Rattle, así que toda su columna solo se ejecuta en el mini PC.

| Caso | Python | Go | Rattle |
|---|---|---|---|
| `A` comienzo del log borrado | Ninguna | `TestNotInLog` (parte) | `another_log` |
| `A` log más corto que lo que se guardó | `test_another_log`, que cambia el offset guardado | `TestNotInLog` (parte) | `another_log` |
| `B` tópico que no existe | `no_topic`, `test_a_topic_that_never_comes` (parte) | `TestTopicThatIsNotThere` (parte), `no_topic` (a mano) | `no_topic` |
| `C` dos programas juntos | Ninguna. Con el offset cambiado a mano: `test_somebody_else_moves_the_offset` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `together` |
| `C` fila del offset borrada | `test_somebody_else_moves_the_offset` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `together` |
| `D` rechazo de otro log | `test_another_log_with_the_same_name` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `another_log` |
| `E` sin permiso, `42501` | `test_which_errors_pass` (parte), sin base de datos | Ninguna | `refused_by_postgres` |
| `E` tabla que falta, `42P01` | `test_which_errors_pass` (parte), sin base de datos | `TestWhichErrorsPass` (parte), sin base de datos | `refused_by_postgres` |
| `F` transacción cancelada | `test_records_of_a_transaction_that_was_cancelled`, `cancelled` | `TestMarksOfTransactions` (parte), `cancelled` (a mano) | `cancelled` |
| `G` las líneas perdidas se cuentan | `full_log`, `test_a_full_pipe_waits_for_nobody` (parte) | `TestLostLines` (parte), `TestPipeThatFillsUp` (parte), `full_log` (a mano) | `full_log` |
| `H` cuota | Ninguna | Ninguna | `check_kafka.py` (parte) |
| `H` lote comprimido | Ninguna | Ninguna | `check_kafka.py` (parte) |
| `I` contraseña incorrecta, un intento | `test_a_wrong_password` | `TestStops` | `refused_by_postgres`, también 3 segundos después |
| `J` aviso de Kafka de nuevo cada 30 s | `no_topic`, solo para el tópico que falta | `no_topic` (a mano), solo para el tópico que falta | `kafka_long`, `no_topic` |
| `K` espera que se duplica hasta 30 s | Ninguna. Solo la espera de 1 segundo: `test_the_program_in_this_process` | Ninguna. Solo hasta 2 segundos: `TestSignal` | `postgres_late` |
| `L` SIGINT | `test_a_signal_during_an_outage`, `cancelled` | `cancelled` (a mano) | `cancelled` |
| `M` ninguna contraseña en el log | `test_a_wrong_password`, todo programa que los scripts inician | `TestWrongPassword` (parte), todo programa que los scripts inician (a mano) | todo programa que los scripts inician |
| `M` ningún texto de un mensaje rechazado en el log | `full_log` | `full_log` (a mano) | `full_log` |

**Las pruebas que faltan no se escribieron.** La revisión general decide cuáles valen la pena.

## La auditoría de todo el proyecto

27/12/2026, en `main`, en el commit `a3d19e9`. Todo el proyecto se leyó junto con sus textos: el producer y los tres consumers, los clientes y las especificaciones en Rattle, las tablas, los scripts, los tests, el CI y los documentos. La auditoría solo informa. Cada corrección es un pull request propio.

**No se encontró ningún defecto que pierda, repita o guarde datos incorrectos,** ni un secreto en un archivo o en el log. Lo que apareció fueron tests débiles, textos atrasados y código repetido.

| Lo que se encontró | Quién lo corrige |
|---|---|
| Nada muestra que `no_topic` ve un consumer que no avisa. El CI pasaría si alguien quitara esa verificación otra vez | La sesión de Python |
| `check_try.py` con el nombre de un grupo que no existe dijo `0 of 0 cases` y salió con el código 0. `check_consumer.py`, `check_outages.py` y `check_stops.py` dejan fuera un nombre equivocado en silencio | La sesión de Python |
| Las listas de los errores de Kafka que pasan solo se prueban en parte, en Python y en Go. En Go, los límites de 5, 30 y 60 segundos tampoco se prueban | Las sesiones de Python y de Go |
| El job `test` toma hasta unos 8 minutos de sus 10, y dos de sus tres partes terminan de 90 a 200 segundos antes que la otra | La sesión de Python |
| Ninguna verificación compartida corre con el consumer en Go en el CI | La sesión de Go |
| Un feed todo equivocado pone un pedazo de su texto en el log del producer, en varias líneas | La sesión de Python |
| Comentarios en Rattle que dicen más de lo que está probado | La sesión de Rattle, con el formato nuevo |
| `docs/metrics.md` tiene números viejos y cuenta los programas auxiliares de dos maneras | La sesión de Rattle, después de los comentarios |
| El README, el sitio y otras páginas hablaban del consumer como algo por venir. Tres decisiones no decían que otras las cambiaron. La arquitectura no explicaba el consumer | El pull request de esta sección |

**Los comentarios que decían más que la prueba:** `save`, del cliente de PostgreSQL, decía "no guardado" si ningún byte del `COMMIT` salió, y lo que está probado es "no se sabe". `run`, del cliente de Kafka, y `say`, del log del consumer, prometían cosas que solo los tests ven. El código de los tres es correcto. El compilador prueba el código, y nadie prueba un comentario: eso se encontró al leer cada uno al lado de su contrato.

**La gramática de los comentarios** se verificó una vez con LanguageTool, en unos 460 archivos. El único error real fue un artículo del inglés, en dos lugares. Esto no va al CI: dio casi 1.900 avisos, casi todos de nombres del código.

**No verificado:** ningún contenedor y ninguna prueba formal corrieron en la auditoría. Una parte de los tests y la mayoría de las pruebas formales no se leyeron, ni las traducciones palabra por palabra. La causa de la memoria que sube un poco más se buscó en el código y no se encontró: no se conoce.

## Los comentarios del código en Rattle

27/12/2026, en el mini PC. La revisión general empieza aquí. Los comentarios con lista pasan al formato de los de Python, en tres pull requests. Cada contrato se leyó antes de reescribir el comentario.

- **Solo cambian comentarios.** Sin las líneas que empiezan con `///`, cada archivo es idéntico al de `main`.
- **Lo que no tiene nombre en Python** recibe un bloque propio, siempre con el mismo nombre: `System calls:`, `Always:`, `Time:`, `Signals:`, `Not proved:`, `Not checked:` y `Up to who calls:`.
- **`Always:`** tiene lo que está demostrado de toda llamada, como que nunca entra en pánico. Lo que el contrato no dice queda en `Not proved:`.
- **Una función que no puede fallar** dice `Nothing.` en `Raises:`, como también decían los comentarios antiguos.

**Kafka: 25 comentarios en 15 archivos.** Los tres paquetes, `client`, `codec` y `crc32c`, tenían listas. No se encontró ningún defecto en el código ni en los contratos. Estos 11 comentarios antiguos decían más de lo que está demostrado:

| Función | Lo que decía | Lo que está demostrado |
|---|---|---|
| `run` | Una configuración equivocada se rechaza antes de cualquier conexión y sin ningún aviso | Solo que da `Refused`, con el motivo. El contrato no dice que una configuración buena nunca se rechace |
| `run` | `asked` es el offset del último pedido o del próximo, y después de un error que pasa el cliente se conecta de nuevo desde ahí | Solo que no hay nada para el programa entre `saved` y `asked` |
| `save` | Después de una señal no hay otra llamada | Nada sobre señales |
| `open` | Después de cualquier error el socket se cierra | Sin un socket de Linux, no hay nada que cerrar |
| Los seis decodificadores del codec | Todo error tiene el campo y la posición | `Trailing` y ocho errores de un lote, de un registro o de una etiqueta solo tienen la posición, y `UnsupportedVersion` no tiene ninguno de los dos |
| `api_versions_request` | Los campos son los de los archivos JSON de Kafka | Los campos son los de la especificación, que se escribió a partir de los archivos |
| `crc32c` | La definición coincide con el CRC de Kafka | Da los ejemplos de la RFC 3720. El de Kafka es una prueba |

Un comentario decía menos de lo que debía: `ask` también da `Broken` después de una señal, o si pasa el tiempo.

**PostgreSQL: 34 comentarios en 15 archivos.** Los cuatro paquetes, `client`, `codec`, `scram` y `session`, tenían listas. No se encontró ningún defecto en el código ni en los contratos. Estos 8 comentarios antiguos decían más de lo que está demostrado, u otra cosa:

| Función | Lo que decía | Lo que está demostrado |
|---|---|---|
| `save` | `NotSaved` si ningún byte del COMMIT se entregó a Linux, y ninguna señal la interrumpe | `NotSaved` solo si el COMMIT nunca se entregó para su envío, o si PostgreSQL lo rechazó. Después de eso es `NotKnown`, aunque no haya salido ningún byte. Que `poll` ignora un descriptor -1 viene de Linux |
| `lost` | `NotKnown` si el COMMIT se envió, también en parte | Lo mismo que en `save`: también si no salió ningún byte |
| `answer` | Un número equivocado de iteraciones se ve antes que un texto aleatorio o un `Salt` equivocado | Se ve después de ellos |
| `open` | Una contraseña equivocada da `28P01` | Eso viene de PostgreSQL, y solo está probado con tests |
| `close` | Ninguna señal interrumpe la despedida | Lo mismo que en `save`: viene de Linux |
| `passes` | Con cualquier otro código, el mismo error volvería | Solo qué códigos están en la lista |
| `first_message` | PostgreSQL usa el nombre del primer mensaje de la conexión | Solo que el nombre va vacío |
| `write_bind` | Nada en los valores se lee como SQL | Van en una parte propia del mensaje. Lo que PostgreSQL hace con ellos no está demostrado |

- **Algunos decían menos de lo que debían.** `next` omitía algunos motivos de `Body`, `open` y `read` omitían el tiempo que se acaba, y `hear_entry` omitía el cliente sin contraseña.
- **Los estándares:** los comentarios de SHA-256, HMAC, PBKDF2, Base64 y SCRAM ahora dicen que la especificación solo se comparó con el estándar mediante ejemplos.

**El resto: 51 comentarios en 18 archivos.** `consumer` tiene 14 en 10 archivos, `wire` 24 en uno, `line` 8 en dos, `log` 2 en dos, `event` 2 en dos, y `here` uno. No se encontró ningún defecto en el código ni en los contratos. Estos 9 comentarios antiguos decían más de lo que demuestra su contrato:

| Función | Lo que decía | Lo que está demostrado |
|---|---|---|
| `say` | Devuelve `true` si la línea salió entera | Solo que el `true` viene con 0 líneas perdidas en la cuenta. No que la línea es esta, ni que salió |
| `connect` de `line` | Después de cualquier error el socket se cierra | Sin un socket de Linux, no hay nada que cerrar |
| `start` | 8 segundos para todo, y ningún lugar si nunca se guardó nada | El final puede llegar un poco después: solo la despedida tiene 1 segundo. Y solo que la base de datos respondió sin ninguna fila |
| `try_part` | Solo dos cosas pueden atrasar el final, y ninguna señal interrumpe una transacción | El cálculo de la contraseña también puede. Que `poll` ignora un descriptor -1 viene de Linux |
| `write` de `log` | La parte de una línea que Linux aceptó queda ahí, y la próxima línea sigue desde ahí | Solo qué llamadas hace. El resto viene de Linux |
| `rows` | Cualquier otro número de filas deshace la parte | Solo que el comando pide exactamente 1 fila. Quien deshace la parte es el cliente y PostgreSQL |
| `saved_up_to` | Lo que tiene la base de datos es siempre el offset después del último registro guardado | Nada sobre la base de datos |
| `take_part` y `read` | El consumidor se detiene en una versión desconocida | Solo que dan el número de la versión. Detenerse le toca a quien llama |

- **Algunos decían menos de lo que debían.** `write` omitía el reloj antes de 1970, `deadline_in` el mayor momento, `wait_for_it` una respuesta de `poll` que no significa nada, y `try_part` que la conexión puede estar cerrada también después de `Saved`.
- **Tres comentarios de las dos primeras partes cambiaron de nuevo,** en tres archivos: `close` y `save` del cliente de Kafka y `save` del cliente de PostgreSQL no tenían `Raises:`. Si el fallo es una de las respuestas, dice `Nothing besides those answers.`
- **Una especificación cambia, solo en un comentario:** `a RST` ahora es `an RST` en `line/specs/Socket.antt`.

**En total: 110 comentarios en 48 archivos,** y 28 de ellos decían más de lo que está demostrado, u otra cosa.

**Lo que esto enseñó.** El formato nuevo se pidió solo para facilitar la lectura. Pero, en un párrafo, una frase demostrada y otra que solo es verdad parecen iguales. Con `Returns:`, `Raises:` y `Not proved:`, cada línea necesita un lugar, y para elegirlo hay que preguntar qué dice el contrato. Esa pregunta encontró la mayoría de los 28.

- **Una segunda lectura también ayudó.** Una auditoría leyó los comentarios con los contratos al lado y encontró la configuración rechazada de `run`, el COMMIT de `save` y el `true` de `say`. Después del de `save`, el mismo error se encontró en `lost`.
- **Nadie demuestra un comentario.** El compilador demuestra que el código hace lo que dice el contrato. No lee el `///`, así que un comentario puede estar equivocado con todo en verde. Solo lo ve una persona o una revisión que lea los dos.
- **Ninguno de los 28 escondía un defecto en el código.** El código hacía lo que dice el contrato, y el comentario prometía más, u otra cosa. Pero quien confía en el comentario y no lee AnTT contaría con una promesa que nadie demostró.

## Las verificaciones rechazan un grupo que no existe

27/12/2026. La auditoría del proyecto no encontró ningún defecto en los datos. Encontró algunos en las verificaciones, y cada uno se confirmó antes en el código.

- **Un nombre de grupo incorrecto.** `check_try.py` solo con un nombre incorrecto decía `0 of 0 cases` y salía con código 0. `check_consumer.py`, `check_outages.py` y `check_stops.py` se rompían con un error de Python. Con un nombre correcto al lado del incorrecto, los cuatro ignoraban el incorrecto. Ahora un nombre que no es de ningún grupo termina la verificación antes de iniciar cualquier cosa, y cero casos es una falla.
- **Una sola función.** Las líneas que muestran `ok` o `WRONG` y eligen el código de salida estaban en cinco scripts. Ahora están en `verdict`, en `check_sql.py`, y la elección de los grupos está en `named`.
- **Un consumer mudo.** Ninguna prueba mostraba que `no_topic` lo ve. Ahora una lo muestra, sin ningún servidor: un programa pequeño escribe un log con las horas que dice la prueba. También intenta avisos que llegan demasiado temprano, demasiado tarde o una sola vez, y logs de `kafka_long` y de `postgres_late`. En `check_consumer.py`, `without_kafka` recibió lo mismo. Los otros grupos necesitan un servidor real para decir algo, y por eso quedan como estaban.
- **`docker()` no era igual en los dos lugares.** Las dos funciones fallaban con errores diferentes, y `check_kills.py` esperaba uno de ellos mientras PostgreSQL vuelve. Ahora espera el que quedó. `free_ports` también es una sola.
- **Cosas pequeñas:** 12 funciones internas recibieron docstring, y tres entradas sin uso salieron de `text_check.toml`. El texto `a RST` sigue en un comentario de `rattle/line/specs/Socket.antt`, porque `rattle/` no cambió aquí.

**Visto fallar:** con el `no_topic` de antes de la [corrección](#el-consumer-en-python-avisa-que-el-tópico-no-existe), los cuatro logs incorrectos de un tópico ausente pasan, y la prueba falla. Otras siete roturas se vieron: los nombres sin rechazo, cero casos como correcto, un caso incorrecto como correcto, el tiempo entre dos avisos de Kafka, las esperas reales por PostgreSQL, avisos repetidos sin Kafka, y el error antiguo en `check_kills.py`.

## Tres correcciones pequeñas en el consumer en Go, después de la auditoría

27/12/2026, en un contenedor en la nube con 4 núcleos. La auditoría del final de la fase encontró tres puntos en Go. Los tres eran verdad en el código.

- **Los errores de Kafka que pasan:** las pruebas solo habían intentado uno de los 8 de la [decisión 21](../adr/0021-how-long-to-wait-and-when-to-stop.es-419.md). Ahora `TestEveryErrorOfKafka` le da al lector cada error de Kafka, por su número: los 8 pasan, los 3 de un tópico ausente esperan su límite, y los demás detienen al lector. El número 1 queda afuera, porque le pregunta a un Kafka real, y está en `TestNotInLog`. La prueba `TestDefaultLimits` tiene los 5, 30 y 60 segundos del programa.
- **Una línea que prometía otro intento:** si la señal llegaba durante un intento que fallaba, el log decía `trying again in 1 s`, y después que el programa se detuvo. Ahora no hay esa línea, como en Rattle ([decisión 61](../adr/0061-what-the-program-carries-to-the-next-part.es-419.md)). La prueba corta la conexión de una parte que se está guardando, después de la señal.
- **Una prueba de un texto que nadie lee:** un comentario decía que `unknown version 2 of the message` va al log. El log tiene otra frase, `offset 96: version 2 is unknown`, que `TestSharedTopic` verifica. Por eso la prueba salió.

**Roto a propósito,** un cambio a la vez:

| Lo que se cambió | Lo que lo vio |
|---|---|
| Cada uno de los 8 errores y de los 3, fuera de su lista | `TestEveryErrorOfKafka`, las 11 veces |
| Un mensaje corrupto pasa | `TestEveryErrorOfKafka` |
| Cada uno de los tres límites, con 1 segundo más | `TestDefaultLimits` |
| El código de antes, con la línea después de la señal | La prueba nueva de la señal, y ninguna otra de su paquete |
| Otro número en la versión desconocida | `TestSharedTopic`, sin necesitar la prueba que salió |

## Los comentarios del código en Go

27/12/2026, en un contenedor en la nube. El responsable del proyecto quiere el formato de los comentarios de Python también en Go, como en Rattle. El código de cada función se leyó antes de escribir de nuevo su comentario.

- **41 comentarios en 13 archivos** tienen ahora `Args:`, `Returns:` y `Raises:`, y bloques como `Time:` y `Up to who calls:` donde hacen falta. Una función obvia se queda con su única frase, y también las pruebas y el paquete `servers`, que solo ellas usan.
- **Solo cambian comentarios.** El parser de Go leyó los 35 archivos sin los comentarios, antes y después, y lo que imprimió es igual.
- **No se encontró ningún defecto en el código.** Estos 6 comentarios antiguos estaban mal, o dejaban algo afuera:

| Función | Lo que decía el comentario | Lo que hace el código |
|---|---|---|
| `kafka.New` | Cada problema que pasa va a `warn` | Cada tipo va solo una vez en una caída, y otra vez después de 30 segundos |
| `kafka.New` | El lector empieza después de una posición | Empieza en el último `record` que se guardó, y no lo entrega |
| `Reader.Close` | Termina las conexiones | Espera 500 ms, y la biblioteca todavía puede estar cerrando |
| `Reader.question` | La cuenta vuelve a empezar en dos casos | Hay un tercero: el tópico está ausente |
| `Reader.problem` | No da error si este pasa | Tampoco mientras el tópico está ausente hace menos de 60 segundos |
| `Store.savePart`, `Store.write` | Una fila que ya está ahí lleva a una nueva lectura del offset | Un offset que otra persona movió también, sin esa fila |

**Lo que no se verifica:** ninguna herramienta compara un comentario con el código. Solo quien lee los dos ve un error.

## Lo que la auditoría encontró en el consumer y en el producer

27/12/2026. Cuatro cosas, cada una confirmada antes en el código. La última vino del CI, y no de la auditoría.

- **Los errores de Kafka no tenían prueba.** Nada verificaba los 8 códigos que pasan, por el [ADR 21](../adr/0021-how-long-to-wait-and-when-to-stop.es-419.md), ni los que cuentan como tópico ausente. Ahora una prueba del consumer en Python lee los códigos del ADR. También intenta los que detienen, un error fatal, y que los 60 segundos empiezan de nuevo si Kafka tiene otro problema.
- **Una línea sobre un intento que no vendría.** Si una señal llegaba durante un guardado que fallaba, el de Python escribía `trying again in 1 s`, y entonces salía. Ahora no escribe nada, como el de Rattle ([ADR 61](../adr/0061-what-the-program-carries-to-the-next-part.es-419.md)), y `docs/consumer.es-419.md` lo dice. El de Go tenía la misma línea, y su parte llegó [antes](#tres-correcciones-pequeñas-en-el-consumer-en-go-después-de-la-auditoría), en la pull request 109.
- **Un pedazo del feed en el log.** Si el feed entero venía mal, el log recibía el error de `pydantic` como era: varias líneas, con una parte del texto. Ahora lo escribe `explain`, en una línea y sin ningún valor, como ya lo hacía para un evento. Los otros errores de una lectura también empiezan con su tipo, como `HTTPError`.
- **Un lote que llegó en dos.** En el CI de la pull request 111, el caso `5 an unknown version` de `check_kafka.py` quería tres registros en un lote y encontró 2 lotes. `flush` no espera a `linger.ms`, y por eso `librdkafka` puede enviar el primer registro solo. Con su broker simulado, eso ocurrió en 52 de 60 intentos, y en 48 de 60 con el tópico ya conocido y el procesador ocupado. Con un Kafka real, aquí, no ocurrió en 300 intentos, la mayoría con el procesador ocupado, así que el CI es el único lugar en el que el caso falló por sí solo. Ahora el script escribe los bytes del lote, y nada puede dividirlo.

Con un producer que envía cada registro solo, que es el peor caso, `5 an unknown version` y `9 a compacted topic` fallaban antes y pasan ahora. El segundo tenía el mismo problema: sin ningún lote de más de un registro, no había huecos. `11 compression` pasa en los dos, porque no cuenta lotes.

**Visto fallar:** 17 roturas, todas en Python, entre ellas cada uno de los 8 códigos y cada uno de los 3 de un tópico ausente.

## El comentario de cada función en Go

27/12/2026, en un contenedor en la nube. La regla nueva del responsable del proyecto: toda función tiene un comentario con los bloques que valen para ella, sin excepción para las internas, el paquete `servers` y las pruebas. Y quien cambia una función cambia su comentario en el mismo pull request.

- **147 funciones no tenían bloques,** o no los tenían todos. Ahora los tienen. El código de cada una se leyó antes, y no se encontró ningún defecto en él.
- **El único código que cambió es el verificador,** en `go/internal/style`. Los demás archivos, sin los comentarios, son iguales antes y después.
- **`scripts/check_go.sh` ahora falla** si falta un comentario o un bloque, o si un bloque está ahí para nada. También compara los nombres en `Args:` con los parámetros, en su orden: uno que falta, que sobra o que cambió falla.
- **Lo que no cuenta como argumento:** la `t`, la `b` y la `m` de `testing`, y los que no tienen nombre, que la función no usa.
- **`Raises:` es para aquello con lo que la propia función falla.** Una función que solo hace un error para que otra lo dé tiene ese error en `Returns:`. Una función auxiliar que detiene la prueba lo dice en su frase.

**Roto a propósito.** `TestWrongComments` tiene 14 funciones con un comentario equivocado y 3 con uno correcto. Después se quitó cada regla de la verificación, una a la vez, y la prueba falló todas las veces. En los archivos reales, un argumento que cambió de nombre, uno que faltaba, uno de más y un `Returns:` que faltaba se vieron todos.

**Lo que la verificación no ve:** si una frase es verdad. Solo lo ve quien lee el código al lado.

## El consumer en Python pasa por todos los grupos de check_stops.py

27/12/2026. En el CI, solo pasaba por tres de los ocho grupos. Los otros cinco miraban frases que son solo del consumer en Rattle, o medían esperas. Ahora pasa por todos, con servidores reales.

| Grupo | Lo que necesitó |
|---|---|
| `postgres_late` | Nada |
| `kafka_long` | Dejar fuera el final de un aviso de `librdkafka`, que tiene un tiempo que cambia |
| `refused_by_postgres` | Sus palabras para tres errores de PostgreSQL |
| `another_log` | Sus palabras para un offset fuera del log, y los avisos que pueden llegar antes de detenerse |
| `together` | Ver lo que su cliente le pide a Kafka |

- **Las palabras están en un solo lugar,** `Words`, en `check_stops.py`. Las del programa en Rattle son las iniciales, letra por letra, y por eso se verifica como antes. La prueba pone las de Python en su lugar. Cada una es una frase que `docs/consumer.es-419.md` permite.
- **El cliente salía del intermediario.** Dos grupos miran lo que pasa entre el programa y Kafka. `librdkafka` sigue hacia la dirección que Kafka informa, y por eso salía del intermediario después de la primera pregunta. Para ella, el intermediario ahora cambia ese puerto por el suyo. Para el de Rattle sigue sin cambiar nada.
- **En el CI,** cuatro grupos se ejecutan a la vez, para que haya 8 servidores, y no 16.
- **`together` falló una vez en el CI,** en la tercera ejecución, y el error era de la verificación. Ella detiene un programa en el medio, y tomaba una nueva pregunta a Kafka como señal de que los tres primeros registros estaban listos. `librdkafka` pregunta por sí sola, antes de que el programa los tenga. Ese programa había empezado 1,3 segundos después del otro, y por eso se detuvo demasiado temprano, y después recibió cuatro registros a la vez. Dijo la frase correcta para eso: `not from 0 to 4`, y no `from 3 to 4`. Con la misma demora, el grupo falló 3 veces de 3. Ahora la verificación espera antes a que el programa diga que pasó de los tres, y pasa 3 veces de 3. El de Rattle solo pregunta después de guardar, y por eso nada cambia para él.

**Visto fallar:** siete copias incorrectas del programa, cada una en el caso que mira eso. Tenían la espera más larga de 20 segundos, el aviso de nuevo después de 20, ninguna comparación con el último registro, ningún límite en la frase, ninguna atención a un offset que otra persona movió, y un nuevo intento después de la falta de permiso y después de una contraseña incorrecta.

**Sin verificar:** el programa en Rattle con el script como está ahora. Sus palabras y su intermediario son los mismos, pero solo la máquina que tiene el compilador puede ejecutarlo.

**Tampoco verificado:** una máquina muy ocupada. `postgres_late` mide las esperas con 0,5 segundos de margen, y en el CI se ejecuta al lado de otros tres grupos. La regla es que lo que mide tiempo se ejecuta solo, así que ese margen puede ser corto ahí. Pasó en la primera ejecución, en la que el job entero tardó 240 segundos.

## El comentario de cada función en Rattle

27/12/2026, en la mini PC. La misma regla de Go, para las 1.011 funciones de `rattle/`.

- **483 funciones no tenían los bloques que valen para ellas,** o no los tenían todos, y 14 de ellas no tenían ningún comentario. Ahora los tienen, en cuatro pull requests de comentarios y en este. El código y el contrato de cada una se leyeron antes, y no se encontró ningún defecto en ellos.
- **El código es el mismo.** Sin las líneas que empiezan con `///`, cada archivo es idéntico al de antes.
- **Lo que no está probado va en `Not proved:`,** también en las funciones internas. Las frases del log y casi todo `program.rt` no tienen un contrato sobre lo que hacen, y los comentarios lo dicen.
- **`scripts/scan_rattle.py` ahora falla** si falta un comentario o un bloque, o si un bloque está ahí para nada. También compara los nombres en `Args:` con los argumentos, en su orden. No necesita el compilador, así que el CI también lo ejecuta.
- **Lo que no cuenta:** `self` y los argumentos sin nombre. Un bloque que solo dice `Nothing` puede quedarse, porque una función pública que no puede fallar tiene que decirlo en `Raises:`.

Estos 7 comentarios antiguos estaban equivocados:

| Función | Qué decía | Qué hace el código |
|---|---|---|
| `work` del consumer | Una señal solo se ve entre dos partes | También detiene un intento que abre una conexión y lee el offset |
| `next_part` del consumer | La parte tiene que estar después del offset de la base | Puede estar en ese offset, que es el próximo por guardar |
| `reason` de `line` | Un error es de una conexión perdida, o un defecto | `Lost` es también para lo que le falta a Linux por un momento, como memoria |
| `told_offset` de `saver` | Un texto que dice que no hay offset | Dice `null` para una fila con cualquier otra cosa, o cuántas filas hay |
| `with`, en las pruebas de `event` | Los bytes cambian a partir de un lugar | Solo cambian tantos como son los nuevos |
| `with_headers`, en las pruebas del codec de Kafka | Hace un registro, con un argumento que no existe | Hace un lote entero |
| `refused`, en las pruebas de Base64 | El texto no tiene bytes | Dice si `decode` rechaza el texto |

Otros tres no estaban equivocados, sino incompletos: `decode_records`, `skip_tagged_fields` y la lectura de ApiVersions decían solo uno de los dos errores de un varint. Puede ser demasiado largo, y su valor también puede no caber en el número.

**Los comentarios nuevos también tuvieron errores.** Dos decían más de lo que está probado: dónde queda `input` después de un error, en `wire`, y que el offset solo avanza si algo se guardó, en `after` del consumer. Otros dos decían que una función no tiene contrato, y tiene uno pequeño. El primero se vio en una segunda lectura de los contratos, y los demás los vio el responsable del proyecto. Ninguna verificación ve eso.

**Roto a propósito.** La prueba de `scan_rattle.py` tiene 15 funciones con un comentario equivocado y 11 textos que tienen que pasar. Después se quitó cada una de 20 partes de la verificación, una a la vez. La primera vez, la prueba no vio una de ellas, la del bloque con título y nada debajo, y ahora la ve. En una copia de un archivo real, un argumento que cambió de nombre, uno que faltaba, uno de más, un `Returns:` que faltaba y un archivo sin comentarios se vieron todos.

**Los programas en Rattle se probaron de nuevo,** con servidores reales, en la `main` del commit `eed756c`. Las verificaciones se ejecutaron una a la vez, sin nada más al lado:

| Verificación | Programa | Casos que pasaron |
|---|---|---|
| `check_kafka.py` | `reader` | 15 de 15 |
| `check_stops.py` | `consume` | 67 de 67 |
| `check_outages.py` | `consume` | 107 de 107 |

Esto cierra el primer "Sin verificar" de la sección anterior a esta: el programa en Rattle pasa con `check_stops.py` como está ahora.

## El consumer en Go también pasa por todos los grupos de check_stops.py

27/12/2026, en un contenedor en la nube con 4 núcleos. La auditoría vio que ningún grupo de `check_stops.py` se ejecutaba en el CI con el programa en Go: solo se habían ejecutado a mano. Ahora se ejecutan los ocho, con servidores reales.

- **No se encontró ninguna diferencia en el programa.** Pasó los 68 casos la primera vez, y nada en `go/` cambia.
- **Sus palabras** están en la prueba, al lado de las de Python: cinco frases de `franz-go` y de `pgx`, que `docs/consumer.md` permite. No tiene ninguna otra excepción. En 14 ejecuciones de `another_log`, 12 de ellas de a cuatro, no dio ningún aviso antes de detenerse, así que la prueba no permite ninguno.
- **`together` también lo espera.** `franz-go` también pide más por su cuenta, como `librdkafka`. Pero nunca sale del puerto que recibió, así que el `relay` no cambia nada para él, como para el programa en Rattle. Ahora son dos campos de `Words`, `asks_ahead` y `leads`. Las líneas que la verificación espera, con `next offset 3` o `from offset 3` al final, son las que el programa en Go escribe.
- **Dónde se ejecuta:** en el job `go`, después de `check_go.sh` y no al lado, porque `postgres_late` y `kafka_long` miden cuánto espera el programa. Se ejecutan cuatro grupos a la vez, así que hay 8 servidores, un Kafka y un PostgreSQL para cada grupo.
- **Cuánto cuesta:** en el CI, el job `go` tardó 342 segundos, y 159 de ellos son del paso nuevo. Antes, tardó 152 y 185 en dos ejecuciones. El más largo sigue siendo `test`, con 378, así que el CI entero no tarda más.

**Visto fallar:** diez copias equivocadas del programa, cada una por el grupo que mira eso:

| Lo que se cambió | Lo que lo vio |
|---|---|
| La espera más larga es de 20 segundos | `postgres_late` |
| El mismo aviso de Kafka sale otra vez después de 20 segundos | `kafka_long` |
| Nunca sale otra vez | `no_topic` |
| El primer `record` no se compara con el último que se guardó | `another_log` |
| La frase no tiene los límites del log | `another_log` |
| Un offset después del final de la parte no se mira | `together` |
| Un error de falta de permiso pasa | `refused_by_postgres` |
| Una contraseña equivocada pasa | `refused_by_postgres` |
| Las líneas perdidas solo se cuentan hasta 9 | `full_log` |
| Solo se leen los `records` de transacciones terminadas | `cancelled` |

**No verificado:** el programa en Rattle con los dos campos nuevos de `Words`. Solo la máquina con el compilador puede ejecutarlo.

## El comentario de cada función en Python

27/12/2026, en un contenedor en la nube. La misma regla que en Go: toda función tiene un comentario con los bloques que valen para ella, también las internas, los programas de ayuda y las pruebas. Una `fixture` de `pytest` es un argumento como cualquier otro.

- **En 696 funciones faltaba algo:** 287 en `python/`, casi todas pruebas, y 409 en `scripts/`. Ahora no falta, en dos pull requests. Las funciones de `check_rattle.sh` y del sitio tienen los mismos bloques.
- **Solo cambiaron comentarios.** Sin los comentarios, cada archivo es igual al de `main`, también en su formato. Un script comparó los dos en cada commit.
- **`scripts/check_comments.py` ahora falla** si un archivo, una clase o una función no tiene comentario, o si un bloque falta o no vale. También compara los nombres en `Args:` con los de la función, en su orden. Se ejecuta en el CI en menos de un segundo.
- **`Raises:` también dice lo que viene de una función llamada,** como en el productor, donde el error de `on_delivery` sale por `flush`. Eso se buscó una vez, siguiendo las llamadas, y la verificación no lo hace.
- **De la verificación de Rattle** tiene la forma y las palabras. El código que lee una función es otro, porque el propio Python sabe leer Python, con `ast`.

Algunos comentarios antiguos estaban mal:

| Función | Lo que decía el comentario | Lo que hace el código |
|---|---|---|
| `at_commit` en `check_try.py` | Dice si la conexión continúa | Nunca continúa |
| `load` en `measure_consumer.py` | Hace este número de registros | Puede hacer hasta dos más |
| `test_physical_limits_are_not_checked_here` | El validador en Rattle rechaza el valor | Lo rechazan los tres consumidores |

**Visto fallar:** cada regla de la verificación se rompió, una a la vez, de 22 formas, y una prueba falló en cada una. Una de ellas pasó al principio: un título sin nada debajo contaba como un bloque. Ahora no cuenta.

**Lo que no se verifica:** si una frase es verdad, y si una función que solo llama a algo que falla lo dice en `Raises:`. Las funciones de `check_rattle.sh` y del sitio no tienen verificación: solo quien las lee ve si falta un bloque.

## El código repetido en Rattle que encontró la auditoría

27/12/2026, en la mini PC. La lista tenía siete repeticiones. Seis salieron, cada una en un commit, con 115 líneas que entran y 197 que salen. Ninguna especificación cambia, y ningún `ensures` del consumer quedó más débil.

| Qué se repetía | Qué se hizo | Líneas |
|---|---|---|
| El final de una respuesta de Kafka, donde nada puede sobrar | `nothing_left`, en `compact.rt`, para las cuatro respuestas y para la de un broker que no acepta ApiVersions v3, que tenía el mismo final | 1 menos |
| Cuatro lecturas de un número en `classic.rt` | Usan `read_i16_field` y `read_i32_field` | 29 menos |
| Si un texto es ASCII imprimible, en el consumer y en el cliente de PostgreSQL | El consumer llama a `usable`, que el cliente ahora hace pública. No necesitó un lema nuevo | 21 menos |
| El límite de un mensaje, en dos archivos del consumer | Está solo en `place.rt` | 1 menos |
| `told_broken`, en los cuatro programas de las pruebas | Una biblioteca pequeña, `rattle/line/telling`, solo para ellos | 22 menos |
| El lema `some_same`, en dos archivos | La biblioteca de AnTT ya lo tiene, como `some_inj`. Una tercera copia, en `event`, también salió | 8 menos |

**Lo que se queda: `read_answer` verifica de nuevo el número de la respuesta.** En el cliente de hoy eso nunca encuentra nada, porque `heard` ya rechazó una respuesta con otro número. Eso se probó, pero en un borrador que no está en el repositorio: no hay un lema así que buscar. La verificación se queda porque `read_answer` es pública, y tiene que protegerse sin la ayuda de quien la llama. Quitarla también cambiaría una especificación aprobada.

**Roto a propósito,** y rechazado por el compilador: una `nothing_left` que deja pasar un byte, un Fetch que no la llama, y un consumer que pregunta por ninguna contraseña.

**Puesto a prueba de nuevo,** una verificación a la vez: las 13 de los programas, con servidores falsos y reales, pasaron en todos los casos. Después `check_stops.py` se ejecutó una vez más, solo, con los dos campos nuevos de `Words`: 67 de 67. Esto cierra el "Sin verificar" de la sección "El consumer en Go también pasa por todos los grupos de check_stops.py".

### La velocidad, antes y después

**No cambió.** El programa antiguo es el de `d36c719`, y el nuevo es el de `0c0e341`. El script `measure_consumer.py` se ejecutó solo, y todas las tablas estaban bien al final:

| Inicio | Programa | Carga | Tres rondas de 64.001 registros, por segundo | Una de 300.000, por segundo | Pico de memoria, en KiB |
|---|---|---|---|---|---|
| 18:39 | antiguo | 0,93 | 2.741; 2.752; 2.769 | 3.444 | 26.580 |
| 18:43 | antiguo | 0,92 | 2.782; 2.792; 2.749 | 3.480 | 29.276 |
| 19:07 | nuevo | 0,94 | 2.650; 2.720; 2.670 | 3.320 | 28.952 |
| 19:11 | nuevo | 1,46 | 2.702; 2.676; 2.694 | 3.370 | 27.220 |
| 19:16 | nuevo, perdida | 0,88 | 2.707; 2.779; 2.764 | 3.458 | 27.312 |
| 19:19 | antiguo | 0,84 | 2.747; 2.733; 2.762 | 3.469 | 29.276 |
| 19:23 | antiguo | 0,99 | 2.763; 2.726; 2.760 | 3.450 | 28.180 |
| 19:26 | nuevo | 0,95 | 2.756; 2.753; 2.756 | 3.444 | 27.948 |
| 19:30 | nuevo | 0,84 | 2.742; 2.724; 2.753 | 3.458 | 27.400 |
| 19:33 | antiguo | 0,96 | 2.750; 2.749; 2.747 | 3.314 | 27.984 |
| 19:37 | antiguo | 0,97 | 2.577; 2.601; 2.579 | 3.429 | 29.304 |

- **Antes de la primera línea** hubo otra medida del programa antiguo. Se descartó, porque un script mío usaba un procesador al mismo tiempo.
- **Las dos primeras del programa nuevo fueron un 3% más lentas,** más o menos, que las dos anteriores. Por eso los dos se midieron de nuevo, intercalados.
- **La marcada como perdida no cuenta:** al comienzo, un script que cuenta líneas se ejecutó al lado. Las seis que siguen son las comparadas, todas con la carga por debajo de 1.
- **En esas seis, las medianas son** 2.747 registros por segundo en el antiguo y 2.753 en el nuevo en las rondas cortas, y 3.440 y 3.451 en la larga. Las diferencias son del 0,2% y del 0,3%. Los promedios difieren en el 1,5% y el 1,0%, también a favor del nuevo, pero solo por las dos últimas del programa antiguo.
- **La máquina varía más que el código.** En su última medida, el programa antiguo perdió el 6% en las rondas cortas, sin nada más en ejecución que yo sepa. La causa no se conoce.
- **El pico de memoria tampoco es ganancia ni pérdida.** El mismo programa antiguo tuvo 26.580 KiB en una medida del comienzo y 29.276 en la otra. El nuevo queda entre las dos.

**`docs/metrics.md`** ahora cuenta los programas auxiliares siempre de la misma forma, como pruebas, y `consumer/program` como programa. También dice que los totales son los del final de cada fase.

## La segunda revisión de todo el proyecto

27/12/2026, con `main` en `566fef0`, después de las correcciones de la primera y antes de las imágenes. Todo el proyecto se leyó otra vez contra sus textos, en cuatro partes: los tres consumers lado a lado, las especificaciones de Rattle desde la Fase 2, los textos en los tres idiomas, y el resto.

**No se encontró ningún defecto que pierda, repita o guarde datos equivocados.** Ninguna especificación quedó más débil sin un motivo escrito. Lo que se encontró está corregido en un solo pull request, como pidió el mantenedor:

| Qué se encontró | Qué se hizo |
|---|---|
| El consumer en Python obedecía a las variables del propio PostgreSQL. Con `PGHOSTADDR=127.0.0.2`, fue a esa dirección | Las quita, como el de Go ya hacía |
| `check_rattle.sh` busca la palabra `axiom` en lo que escribe la compilación, y Bazel no escribe nada cuando reutiliza un resultado. Una segunda ejecución decía `no axiom` sin haber mirado | El resumen ahora dice que esa salida es solo de lo que se probó ahora. Para mirar todo, `bazel clean` va antes |
| `scan_rattle.py` pasaba si no encontraba ningún archivo | Falla |
| Cinco textos decían más de lo que está probado, como el README sobre el final de una conexión. Eso viene del tipo, que el compilador no deja que un programa olvide, y no de un contrato | Cada texto dice lo que es |
| La regla de cambiar el mensaje dejaba afuera el consumer en Go | Lo incluye |
| La decisión 56 no decía que la decisión 58 la cambió, y algunas frases del README, del plan y de la arquitectura ya no valían para los tres consumers | Corregido |
| Tres diferencias raras entre los consumers no estaban escritas en ningún lugar | La [página del consumer](../consumer.es-419.md) las tiene |

**Por eso, las líneas `no axiom` de las ejecuciones anteriores no cuentan,** si Bazel reutilizó el resultado. `scan_rattle.py` lee nuestros propios archivos cada vez, y no encontró ninguno. Después, todo se probó desde cero, con un `bazel clean` antes, en 7 min 42 s, y la compilación no escribió ningún axioma.

**La primera corrección estaba mal.** Era una opción que Bazel 9.3.1 no tiene, y detenía toda compilación de `rattle/`. Un ayudante dijo que la había probado, y yo lo escribí sin probarla. La máquina que tiene el compilador la rechazó, antes del merge.

**Un caso de `check_outages.py` falló una vez,** en `main`, en el commit `566fef0`, en uno de los 107. Después de un `docker stop` de Kafka, no faltaba guardar nada cuando el log avisó de la caída. El programa estaba bien, y las tablas también. La prueba tenía una cuenta equivocada: decía que 15.000 registros son más que dos entregas de 4 MiB, y una de ellas tenía 9.500. Si todos llegan antes de que Kafka cierre, no falta nada.

Eso no se repitió en 30 mediciones, 10 de ellas con los otros grupos al mismo tiempo. En todas, el programa había recibido 12.000 registros, y los guardó antes de avisar de la caída, hasta 2,5 segundos después de que Kafka cerró la conexión. Entonces no se sabe cómo aquella ejecución recibió los 15.000. Ahora son 40.000, más que cuatro entregas llenas: en 10 de esas mediciones, todavía faltaban 28.000 cada vez. Con ellos, `check_outages.py` pasó en sus 107 casos, en 86 segundos.

**Sin verificar:** ningún contenedor se ejecutó en esta lectura. Los cuerpos de las pruebas no se leyeron de nuevo, ni las traducciones de las decisiones 1 a 38.

## La imagen del consumer en Go

28/12/2026, en un contenedor en la nube con 4 núcleos, con Docker 29.10.2. Es la primera de las tres imágenes, como pide la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md), y las otras dos siguen su forma. Nada en `go/` cambió.

- **Lo que hay en ella:** el programa y nada más, sin `shell`. Se ejecuta como un usuario sin nombre, el número 65532. El programa tiene 19,9 MB. Comprimida, la imagen tiene 10,1 MB.
- **Cómo se construye:** en dos etapas, con el Go de `go.mod`. Una lista al lado del `Dockerfile` dice lo que Docker recibe: cuatro elementos de `go/` y nada más, así que `.env` y `.git` nunca entran.
- **La primera forma falló en el CI.** Docker recibía solo la carpeta `go/`, y el `Dockerfile` quedaba fuera de ella. El Compose del CI no lee un archivo de afuera sin permiso, salvo que el comando se ejecute desde una carpeta que esté por encima. Aquí eso no apareció, con un Compose más nuevo. Ahora Docker parte de la raíz del proyecto, con esa lista.
- **Cómo se inicia:** `consume-go`, un servicio de Compose con un `profile` propio. Un `up` normal no lo inicia.

**La prueba** construye la imagen y la inicia con ese mismo servicio, un `.env` con comillas, y un Kafka y un PostgreSQL propios. Esta también es la prueba que la decisión 44 dejó para el propio consumer:

| Lo que pasó | Lo que hizo el consumer | Lo que hizo Docker |
|---|---|---|
| 3.000 `records` | Los guardó todos, y rechazó los que debía rechazar | |
| `docker stop` | Salió con código 0, en menos de 5 segundos | Nada |
| Una contraseña equivocada | Salió con código 0, después de una conexión rechazada en el log de PostgreSQL | Nada |
| `kill -9` en medio de una parte | Siguió desde el offset 1.000, sin perder ni repetir nada | Lo inició de nuevo, una vez |

- **El `kill -9` va al proceso,** desde afuera. Después de un `docker kill`, Docker no lo inicia de nuevo, porque alguien pidió ese final.
- **Ninguna contraseña** está en la imagen ni en su historial, ni tampoco el nombre de la variable de una.
- **En el CI,** es un job propio, al lado de los demás. Aquí, tarda 43 segundos, con la construcción de la imagen.
- **Para las otras dos,** la prueba tiene una lista de servicios: un nombre más pasa por todo.

**Visto fallar:** diez cambios, uno a la vez: `restart: always`, `restart: no`, un `shell` alrededor del programa, el usuario `root`, una contraseña en la imagen, una red propia, el tópico que no se entrega, una imagen sin digest, otra versión de Go en `go.mod`, y el programa que sale con código 1.

**Sin verificar:** una computadora que se reinicia de verdad, otra arquitectura que no sea `amd64`, y la imagen con límites de CPU y de memoria, que son del ensayo.

## La imagen del consumer en Python

28/12/2026, en el mismo lugar. Sigue la forma de la de Go, y nada en `python/src/` cambió.

- **Lo que hay en ella:** Python 3.15.3 sobre Debian, los paquetes de `uv.lock` sin las herramientas de desarrollo, y el código del consumer y del producer, porque el primero usa el mensaje y la configuración del segundo. Se ejecuta como `nobody`, que no puede escribir en la carpeta del programa.
- **Su tamaño:** 283 MB en el disco. Comprimida, la imagen tiene 68,1 MB. Los paquetes tienen 73 MB. No usa Alpine porque `confluent-kafka` no tiene nada listo para él.
- **El código se copia, y no se instala.** Instalar el proyecto traería `hatchling` y lo que necesita, y `uv.lock` no fija sus versiones.
- **`uv` solo construye.** Viene de una imagen propia, también con digest, y no va a la final. El programa se inicia sin nada delante, así que la señal de `docker stop` le llega directamente.

**La prueba es la de Go,** con un nombre más en la lista. El consumer en Python pasa por todo la primera vez: 3.000 `records`, `docker stop`, una contraseña equivocada, `kill -9` en medio de una parte, y ninguna contraseña adentro. Aquí tarda 37 segundos. La prueba cambió en dos lugares:

- **Una línea que solo excluye archivos puede tener un `*`.** La lista al lado del `Dockerfile` deja afuera el `__pycache__` que Python hace al lado del código. Las líneas que dejan entrar algo siguen sin poder.
- **La versión de Python** tiene que ser la de `.python-version`.

Antes de eso, `compare_consumers.py` ejecutó la imagen y `uv run consume` en sus dos tópicos, y los dos dejaron lo mismo.

**Visto fallar:** 13 cambios, uno a la vez. En la lista: `.env`, `.git`, todo lo de `python/`, y ninguna primera línea que rechaza todo. En la imagen: otra versión de Python, ningún digest, un `shell` alrededor del programa, el usuario `root`, una contraseña, y nada del código del producer. Y `restart: always`, `restart: no`, y el programa que sale con código 1.

**Sin verificar:** lo mismo que en la de Go. Además, la construcción aquí usó la red de la máquina, con un `proxy`. La normal está en el CI.

## La imagen del consumer en Rattle

28/12/2026, en la mini PC, con Docker 29.10.2. Sigue la forma de las otras dos. Nada en `rattle/` cambió, así que las pruebas del [pull request 129](https://github.com/nielsencampos/rattle-streaming-poc/pull/129) son de este mismo programa.

- **Lo que hay en ella:** el programa y nada más. Tiene 356.512 bytes. Comprimida, la imagen tiene 128 kB. El programa no necesita ninguna biblioteca y no abre ningún archivo, así que nada más tiene que estar allí. Se ejecuta como el usuario 65532.
- **Nada se compila en Docker.** El comando `scripts/build_rattle_image.sh` copia el programa que hizo Bazel a una carpeta fuera de Git, y construye la imagen. El enlace de Bazel sale del proyecto, y Docker no lo sigue.
- **El comando rechaza** un cambio sin commit, un compilador o un Rattle diferente de los que están en `check_rattle.sh`, y un programa que no existe. También rechaza un programa más antiguo que el código, porque el commit de la etiqueta estaría mal. Eso lo dice Bazel, sin compilar nada.
- **Compose solo no la construye:** sin las etiquetas, el `Dockerfile` se detiene, con el nombre del comando.

**La prueba es la de las otras dos,** con un nombre más en su lista, y las tres pasaron:

| Lo que pasó | Lo que hizo el consumer | Lo que hizo Docker |
|---|---|---|
| 3.000 `records` | Los guardó todos, y rechazó los que debía rechazar | |
| `docker stop` | Salió con código 0, en menos de 5 segundos | Nada |
| Una contraseña equivocada | Salió con código 0, después de una conexión rechazada en el log de PostgreSQL | Nada |
| `kill -9` en medio de una parte | Siguió desde el offset 1.000, sin perder ni repetir nada | Lo inició de nuevo, una vez |

- **Es la primera vez que se ejecuta como proceso 1,** que no recibe una señal que no pidió. Recibe SIGTERM, porque lo lee de un `signalfd`.
- **El programa de adentro** tiene el mismo SHA-256 que el de Bazel y que la etiqueta. Una prueba propia lo saca de la imagen y los compara.
- **El CI no construye ni prueba esta imagen,** porque no tiene el compilador. Allí las pruebas se saltan, y el log dice por qué. La imagen solo se publicará en la Fase 7.

**Visto fallar:** doce cambios en la imagen, uno a la vez: `restart: always`, `restart: no`, un `shell` alrededor del programa, el usuario `root`, una contraseña en la imagen, una red propia, el tópico que no se entrega, otro programa, el SHA-256 de otro archivo, la etiqueta de otro commit, el `.env` en la lista de lo que Docker recibe, y Compose sin el comando. El comando también rechazó los cinco casos que tiene que rechazar.

**Sin verificar:** una computadora que se reinicia de verdad, otra arquitectura que no sea `amd64`, y la imagen con límites de CPU y de memoria, que son del ensayo. Los rechazos del comando se vieron a mano, y ninguna prueba los tiene.

## La imagen con el compilador

28/12/2026, en la mini PC. Rattle no tiene un binario listo, y su compilador tomó horas en construirse. Por eso casi nadie podía repetir nuestras pruebas formales. La imagen de la [decisión 63](../adr/0063-an-image-with-the-compiler.es-419.md) tiene el compilador listo y todo lo demás que necesita `scripts/check_rattle.sh`. Ese script no cambió.

**Todo se probó desde cero dentro de ella,** sin ninguna carpeta ni caché de la mini PC, y con el comando del README:

| | 12 procesos, lo normal aquí | 4 procesos |
|---|---|---|
| Resultado | Pasó | Pasó |
| Tiempo, con las descargas | 8 min 26 s | 8 min 31 s |
| Pico de memoria, todos los procesos | 18,9 GiB | 16,7 GiB |
| Disco, además de la imagen | 12 GB | 11,7 GB |

- **El programa es el mismo.** El `consume` hecho ahí tiene el SHA-256 del que se hizo en la mini PC, byte por byte.
- **Tamaño:** comprimida, la imagen tiene 455 MB. En el disco, 1,72 GB. La capa más grande tiene 514 MB en el disco.
- **El aislamiento de Bazel** es `processwrapper-sandbox`, sin `--privileged`. Es el mismo de la mini PC. Le da a cada acción una carpeta propia, pero no corta la red ni esconde el resto del disco.

**Lo que se encontró:**

- **El `antt` listo tenía la carpeta personal de quien lo construyó.** Cargo graba en el programa la ruta de cada biblioteca. Por eso `antt` se hace de nuevo dentro de Docker, en una carpeta que no es de nadie. En nuestros 200 archivos `.antt`, los dos dieron la misma salida o el mismo rechazo.
- **Hay dos `antt`.** El listo solo verifica el formato: ninguna de las 1.932 acciones de las pruebas formales lo nombra, y el paquete `here` se probó en una copia sin él. El otro lo construye Bazel desde el código de Rattle, y 53 de esas acciones lo usan. Ese participa en las pruebas formales.
- **Una biblioteca fue retirada.** `serde_core` 1.0.229 salió de crates.io después del commit de Rattle. El archivo de versiones todavía la trae, pero el script de Rattle que junta las licencias no usa ese archivo, y se detuvo. El `Dockerfile` cambia una copia de ese script, que ahora mira antes lo que trajo el archivo de versiones.
- **El archivo de versiones solo cambia en el asignador de memoria,** que Rattle reemplaza: `mimalloc` queda en la misma versión, y salen cuatro paquetes que solo él usaba. Ninguna otra versión cambia.
- **Nuestra prueba de las imágenes era demasiado estricta:** pedía un digest también en una etapa que parte de otra del mismo archivo. Ahora no lo pide, y todavía falla con una base sin digest.

**Visto fallar:** una prueba formal incorrecta, otro compilador al momento de correrla, un cambio sin commit al construir la imagen, y la imagen iniciada sin el proyecto.

**No verificado:** otra computadora, una computadora con solo 16 GB de memoria, otra arquitectura y la descarga desde el registro, ya que la imagen no está publicada. El CI no la construye.

## Las imágenes son públicas

28/12/2026. El mantenedor publicó la imagen con el compilador, y decidió publicar las de los tres consumers el mismo día, y no solo en la Fase 7. Un contenedor en la nube descargó las cuatro sin iniciar sesión, y los digests son los que envió la mini PC:

| Imagen | Para descargar | SHA-256 |
|---|---|---|
| `tremor-consumer-rattle:phase-5` | 128 kB | `sha256:91ed75808798aee5a346b20768ae7411449196c22434397fbb2c957f7e09980e` |
| `tremor-consumer-go:phase-5` | 10,1 MB | `sha256:c5474d52ed121875dc011f23c876482f90c659a9b3902601670a32ed22ea6ced` |
| `tremor-consumer-python:phase-5` | 68,1 MB | `sha256:bdcc18c40ed1dd1e57b3ef19cf24c6bd43633b7de210b4b1257d6f727352d3a2` |
| `tremor-rattle-compiler:3237c14` | 455 MB | `sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041` |

- **Datos personales:** en todas las capas, etiquetas e historiales de las cuatro, se buscaron la carpeta personal, el nombre de la computadora y el correo del mantenedor, claves de acceso de GitHub y las contraseñas de los servidores, por el nombre de sus variables. No se encontró nada. Los valores de las contraseñas no se buscaron, ya que solo la mini PC los tiene.
- **La de Rattle corrió en otra computadora,** descargada, sin el compilador: un contenedor en la nube, con un Kafka y un PostgreSQL de verdad. Guardó un tópico entero, se detuvo con una contraseña incorrecta y siguió después de que la mataran en medio de una parte.
- **Lo que faltaba: las licencias.** Las imágenes de Go y de Rattle tenían solo el programa, que lleva código de otros proyectos. Esas licencias piden ir con él. Ahora están en `/licenses`: las de Go y de cada módulo, o las de la biblioteca de Rattle. Una prueba nueva las busca, y falló con las dos imágenes de la tabla. La de Python y la del compilador ya tenían las suyas.
- **Las nuevas tienen la etiqueta `v0.3.0-rc.1`,** y pasaron por la misma búsqueda. La de Rattle tiene el mismo programa, byte por byte, y pasó de 128 kB a 182 kB, por las licencias. Las otras dos tienen casi el mismo tamaño.
- **El CI ahora también prueba la imagen de Rattle,** como pedía el plan para cuando fuera pública. La descarga por su digest, corre las mismas pruebas que las otras dos y falla si `rattle/` cambió después del commit de su etiqueta. Entonces cada cambio en `rattle/` necesita una imagen pública nueva. Las pruebas formales siguen en la mini PC.

**No verificado:** la imagen con el compilador, descargada, en otra computadora. Sus pruebas formales corrieron en la mini PC.

## El catálogo del USGS, en un archivo

28/12/2026, en un contenedor en la nube. El [ensayo de la Fase 7](../plan.es-419.md#un-ensayo-de-la-fase-7) necesita la misma carga para los tres consumers. `scripts/capture_catalog.py` descarga el catálogo entero, hasta un día, a un archivo fuera de Git.

- **Guarda lo que respondió el USGS,** y no nuestros mensajes. El único cambio está en los saltos de línea: cada respuesta queda en una línea. Así, cualquier persona puede comparar el archivo con su origen.
- **Nada queda afuera en silencio.** El USGS rechaza un período con más de 20.000 eventos, y el script pide sus dos mitades. Cada respuesta dice cuántos eventos tiene, y el script se detiene si llega otro número.
- **Sigue desde donde se detuvo.** Cada respuesta es un archivo hasta el final. Después de un error espera e intenta de nuevo, hasta cinco veces en total.

**Un pedazo de verdad,** todo lo anterior a 1975, tomó 45 segundos: 97.246 eventos, 7 MB comprimidos. Es el número que cuenta el USGS para el mismo período. El lector del producer los aceptó todos: ninguno estaba malformado, ningún ID llegó dos veces, y estaban en el orden del tiempo. Un mensaje tiene 110 bytes en promedio.

**El catálogo entero,** hasta el final del 27/12/2026, se descargó en la mini PC al día siguiente: 4.937.093 eventos en 416 respuestas, 402.418.555 bytes. El USGS cortó la conexión una vez, y el script pidió de nuevo solo. El SHA-256 está en [catalog.sha256](../../measurements/catalog.sha256).

**No verificado:** si otra descarga da los mismos bytes. No debería, porque el USGS cambia sus eventos.

## El programa del ensayo

28/12/2026, en un contenedor en la nube con 4 núcleos. `scripts/rehearse.py` hace todo el [ensayo de la Fase 7](../plan.es-419.md#un-ensayo-de-la-fase-7) con un comando: llena el tópico con el catálogo, ejecuta las tres imágenes públicas, una a la vez, las mide y compara las tablas.

- **Los programas no cambian.** El administrador dice qué schema usa `tremor_consumer`, con `search_path`, y las migraciones van al mismo schema. Cada ejecución tiene el suyo: `go_1`, `python_1` y `rattle_1`.
- **Cada consumer tiene dos procesadores solo para él:** un hilo de cada uno de dos núcleos, y el otro hilo de esos núcleos queda libre. Kafka y PostgreSQL tienen los demás. Con menos de tres núcleos eso no es posible, y los resultados dicen cuáles se usaron.
- **PostgreSQL compara las tablas,** con `EXCEPT ALL`, porque millones de filas no caben en la memoria del programa.
- **Cada registro del tópico se busca en las tablas.** El mantenedor preguntó cómo se vería una pérdida, y tablas iguales no bastaban: los tres podrían perder el mismo registro. Cada registro tiene una hora que dice su offset, y las tablas guardan esa hora. Así, PostgreSQL busca cada offset, entre los guardados y los rechazados, y cada uno tiene que estar ahí una vez.
- **Las tablas quedan, con `--keep`,** en un PostgreSQL que es solo del ensayo. El mantenedor quiere revisar los datos.
- **Lo extraño reprueba:** una línea del log que una ejecución buena no tiene, una cuenta distinta de la cuenta de las tablas, un consumer detenido por 2 minutos, o un código de salida que no es 0.

**Lo que apareció mientras se hacía:**

| Qué | Qué se hizo |
|---|---|
| Docker contó cero bytes escritos por PostgreSQL, que acababa de escribir sus archivos. El Docker de este contenedor usa la versión antigua de los grupos de control de Linux | El programa no empieza donde nadie cuenta, a menos que `--without-disk` lo diga |
| Docker rechazó `-1` como límite de un log, que debía ser sin límite | El límite es 1.000 GB |
| Un consumer reúne registros por hasta 5 segundos, o 1 MiB ([decisión 19](../adr/0019-checkpoints-that-kafka-waits-for.es-419.md)), entonces la última parte puede esperar registros que nunca llegan | Esa espera cuenta en el tiempo total, y los resultados también la muestran aparte |

**Verificado:** 15.182 eventos reales, todo lo anterior a 1944, en 25 segundos en total. Los tres guardaron 11.983 y rechazaron 3.199, con tablas iguales, y la cuenta de cada log es la de sus tablas. Una prueba envía un consumer a un puerto donde no hay nadie, y el programa dice lo que falta.

**No verificado:** el catálogo entero, la mini PC, y los bytes escritos en disco, que este contenedor no puede contar. Una carga tan pequeña no dice cuál es el más rápido.

## Un notebook mira el ensayo de nuevo

28/12/2026, en un contenedor en la nube. El mantenedor pidió otra mirada a las tablas del ensayo, de la forma que conoce del trabajo con datos: primero la forma de cada tabla, y después las filas lado a lado por su clave de negocio. [notebooks/rehearsal-phase-5.ipynb](../../notebooks/rehearsal-phase-5.ipynb) lo hace con pandas, y también da las pérdidas y los tiempos. Solo lee. Sus paquetes están en un grupo propio, así que los programas y las imágenes no los tienen.

**Con 97.246 eventos reales,** encontró lo mismo que el programa: ninguna diferencia en las cuatro tablas, y ningún registro perdido. Con tablas que una prueba cambió a propósito, cuenta lo que falta.

**Lo que mostró:** los resultados del programa dan la espera antes de la última parte, y esa no siempre es la espera por registros que nunca llegan. La última respuesta de Kafka puede tener más de una parte, y en el de Rattle los 5 segundos quedaron una parte antes. El notebook da la mayor espera de todas. Está en el tiempo total de los tres, hasta 5 segundos, lo que importa en una ejecución de 20 segundos y no en una de 20 minutos.

**No verificado:** la memoria y el tiempo que necesita para los 4.937.093 eventos.

## El ensayo de la Fase 7, con el catálogo completo

28/12/2026, en el mini PC. El mantenedor lo ejecutó y después miró las tablas en el notebook. **Es un ensayo: una ejecución de cada uno, siempre en el mismo orden. No dice cuál es el más rápido. Los resultados definitivos llegan solo en la Fase 7.**

### Lo que muestra

**Los tres dejaron las mismas tablas y no perdieron nada.** Leyeron los mismos 4.937.093 eventos reales, todo lo que el USGS tenía desde 1728 hasta el 27/12/2026. Dos programas lo dicen, cada uno a su manera: `rehearse.py`, dentro de PostgreSQL, y el [notebook](../../notebooks/rehearsal-phase-5.ipynb), con pandas.

|  | Go | Python | Rattle |
|---|---|---|---|
| Guardados | 4.762.990 | 4.762.990 | 4.762.990 |
| Rechazados: sin magnitud | 171.360 | 171.360 | 171.360 |
| Rechazados: sin profundidad | 1.948 | 1.948 | 1.948 |
| Rechazados: magnitud fuera del límite | 795 | 795 | 795 |
| Perdidos o repetidos | 0 | 0 | 0 |
| Filas diferentes de las de Go |  | 0 | 0 |

Solo las horas en que se guardaron quedaron fuera de la comparación. Ninguna imagen y ningún programa tuvo que cambiar durante el ensayo.

### Lo que midió

|  | Go | Python | Rattle |
|---|---|---|---|
| Tiempo total | 18 min 14 s | 18 min 57 s | 19 min 52 s |
| Registros por segundo | 4.513 | 4.343 | 4.144 |
| Tiempo de procesador del consumer | 44 s | 731 s | 131 s |
| Pico de memoria del consumer | 66 MiB | 127 MiB | 28 MiB |
| Tiempo de procesador de PostgreSQL | 1.071 s | 1.068 s | 1.152 s |
| Escrito en el disco por PostgreSQL | 24,0 GB | 11,2 GB | 11,3 GB |
| Tiempo de un lote: la mitad tarda hasta, y 99 de 100 hasta | 222 y 242 ms | 219 y 242 ms | 241 y 267 ms |
| Entre dos lotes, mediana | 1 ms | 12 ms | 1 ms |

**Corregido el 29/12/2026:** los bytes escritos en el disco son unas tres veces los reales, porque cada escritura se contó en las tres capas del disco. Los 289 MB de abajo son unos 96. Las proporciones entre las ejecuciones son las que da Docker, y el doble del primero en ejecutarse probablemente también es un error de cuenta, como lo fue la mayor parte en las nueve ejecuciones de la Fase 7 ([diario](phase-7.es-419.md#las-nueve-ejecuciones)).

- **El límite es PostgreSQL.** Usó casi un núcleo entero en las tres ejecuciones, así que los tiempos totales son cercanos: 9% entre el primero y el último. El lenguaje se nota en el procesador y en la memoria del consumer.
- **El tiempo de un lote, en el log, es solo el de guardar.** No tiene el tiempo de decodificar y de verificar, que es donde Python tarda más. Para comparar, use los registros por segundo.
- **La velocidad sube y baja en los mismos lugares en los tres,** así que la mayor parte de eso viene de los datos. En el ensayo más pequeño, un lote con muchos eventos rechazados fue más rápido: un evento rechazado va a una tabla pequeña, y uno bueno va a dos grandes.
- **La memoria deja de crecer** en los tres. La de Rattle se detiene en el primer minuto.

Los números de cada segundo, los logs completos y la máquina están en `measurements/phase-5/rehearsal/`, como salieron. Algunos programas del escritorio estaban abiertos durante las ejecuciones.

### Preguntas para la Fase 7

| Lo que se vio | Lo que se sabe | Lo que falta |
|---|---|---|
| PostgreSQL escribió el doble en el disco en la ejecución de Go | Las tablas tienen el mismo tamaño, y el registro de cambios de PostgreSQL también, casi. El exceso sigue durante toda la ejecución, y no solo al principio | La causa. Go también fue el primero en ejecutarse, y solo otro orden separa las dos cosas |
| Un lote de Rattle tarda 9% más, durante toda la ejecución | PostgreSQL usó 80 s más de procesador. Rattle envía números enteros, y el SQL los convierte en decimales ([decisión 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)) | Medir si esa es la causa |
| Un lote de Rattle tardó 2,6 s | PostgreSQL no usó procesador durante 2 segundos, justo después de escribir 289 MB en un segundo. Esperó al disco | Nada |

**Lo que decide: la Fase 7 usa el catálogo completo, sin corte.** Cada ejecución tarda unos 20 minutos, así que las nueve tardan unas 3 horas.

### Cuánto costó cada uno

El mismo resultado, con un esfuerzo muy diferente. Las líneas se cuentan como en las [métricas](../metrics.es-419.md), con los comentarios y sin las pruebas.

|  | Programa | Especificación | Demostración | Código de fuera |
|---|---|---|---|---|
| Python | 1.580 líneas | ninguna | ninguna | los clientes de Kafka y PostgreSQL |
| Go | 2.663 líneas | ninguna | ninguna | los clientes de Kafka y PostgreSQL |
| Rattle | 16.179 líneas | 7.289 líneas | 16.999 líneas | ninguno |

**Corregido el mismo día:** la línea de Go decía 3.401. Contaba las 738 líneas de `go/internal/servers`, que solo los tests usan.

**La línea de Python es solo de su carpeta,** `tremor_consumer`. También usa dos archivos del producer, con 383 líneas: `message.py`, que lee el mensaje, y `settings.py`. La línea de Go tiene su propio código para los dos. Una parte de `message.py` solo escribe el mensaje, y el consumer no la usa.

**No es una comparación de lenguajes.** Python y Go usan clientes listos, y el de Rattle tiene los suyos, escritos desde cero. Buena parte de la diferencia es eso. Lo que el esfuerzo compra está en las partes demostradas, y los diarios dicen cuáles son.

**No verificado:** la demora entre Kafka y la tabla, porque aquí la hora en Kafka es inventada. Eso necesita el producer en vivo.

## El final de la fase

28/12/2026. La fase fue del 25/12/2026 a este día. Lo que pidió el plan, y dónde está:

| Pedido | Entregado |
|---|---|
| El consumer en Rattle, como un servicio que siempre exige la contraseña | `rattle/consumer`, con el camino del offset probado |
| Los consumers en Python y en Go, para verificarlo | Los tres dejan las mismas tablas, también con el catálogo completo |
| Una prueba de caída | El programa y sus servidores muertos, detenidos y congelados: nada perdido ni repetido |
| Un `record` sin hora, y cuántos eventos por segundo | Los dos arriba, en esta página |
| El ensayo de la Fase 7 | [Pasó](#el-ensayo-de-la-fase-7-con-el-catálogo-completo). La Fase 7 usa el catálogo completo |

**La auditoría del final de la fase no encontró ningún defecto en los programas,** y encontró dos frases viejas en el README: una decía que faltaban las imágenes y el ensayo, y la otra que el consumer en Rattle solo corre donde está el compilador. Las dos están corregidas. Leyó lo que cambió desde la lectura de antes de las imágenes, y el centro del consumer en Python. No leyó todo el proyecto de nuevo.

**Un test falló dos veces en el CI, y la causa no está demostrada.** En `TestKafkaGoesAway`, de Go, Kafka no volvió, [una vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52310331833/attempts/1) después de que se lo mató y [una vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52327688031/attempts/1) después de que se lo detuvo. Las dos veces, la segunda ejecución pasó. Docker todavía puede mostrar un contenedor como activo hasta unos 160 ms después de su final, y Compose podría entonces dejarlo como está. Después de la primera falla no se cambió nada, porque 101 muertes seguidas de un inicio, aquí, nunca fallaron. Después de la segunda, el test espera hasta que Docker ya no muestre el contenedor como activo, y solo entonces lo inicia de nuevo. `test_outages`, de Python, hace lo mismo y recibió la misma espera. La falla nunca apareció fuera del CI, así que solo las próximas ejecuciones allí pueden mostrar que esa era la causa.

**Queda para la Fase 7:** las [tres preguntas](#preguntas-para-la-fase-7) del ensayo, y las medidas finales.
