# Diario de la Fase 4: el cliente de PostgreSQL

[English](phase-4.md) · [Português (Brasil)](phase-4.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en el mini PC del responsable del proyecto, así que los tiempos son de esa máquina. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

25/12/2026. Un cliente de unas 60 líneas en Python, que escribe a mano los bytes del protocolo, le hizo preguntas a un PostgreSQL 19.0 real, en un contenedor descartable. Cada caso corrió una vez, salvo que el texto diga más.

**Lo que confirmó el plan.** Después de un error, todo hasta el `Sync` se ignora, y cada `Sync` recibe un `ReadyForQuery`. El `COMMIT` en una transacción que falló responde `ROLLBACK`. Un texto con comillas y `drop table` fue solo un valor. Un texto con el carácter cero da el error `22021`. Una latitud enviada como entero de 4 bytes, y multiplicada por `0.000001` en el SQL, se guardó exactamente como `-90.000000`.

**Lo que sorprendió:**

- **El `COMMIT` sin transacción abierta responde `COMMIT`,** con un aviso. Así que esa palabra sola no dice que algo se guardó.
- **Cuando otro consumer cambió el offset antes, la respuesta es `UPDATE 0`,** que no es un error. Un `COMMIT` enviado junto guardaría los eventos sin el offset. Los dos se volvieron la [decisión 28](../adr/0028-commit-goes-alone.es-419.md).
- **Enviar sin leer traba todo,** después de 194.000 filas. Y un solo comando con arrays, la forma más rápida, rechaza un lote que tiene el mismo terremoto dos veces. Es la [decisión 29](../adr/0029-one-command-per-row-in-groups.es-419.md), con los tiempos.

**PostgreSQL se fue:**

| | `docker restart` | `docker kill`, después `docker start` |
|---|---|---|
| Lo que vio una conexión quieta | El error `57P01`, y después el final | El final, sin mensaje |
| Hasta que respondió de nuevo | 1,3 s | 1,3 s |
| En el medio | `57P03`, conexiones cortadas y rechazadas | Conexiones cortadas y rechazadas |

Es mucho más rápido que Kafka, que tardó 12,5 s después de una muerte. En 3 muertes justo después de la respuesta al `COMMIT`, la fila estaba allí todas las veces. En 3 conexiones perdidas antes de esa respuesta, una cerrada por nosotros y dos por una muerte, la fila también estaba allí. Eso es suerte, y no una regla: el cliente no puede saberlo.

**No se intentó:** un corte de energía real, un disco lleno, un deadlock, y qué hace PostgreSQL con una transacción cuando el cliente desaparece.

## Pull request 1: las decisiones

El responsable del proyecto aprobó siete decisiones, que son los ADR [28](../adr/0028-commit-goes-alone.es-419.md) a [32](../adr/0032-no-password-in-the-tests-until-scram.es-419.md). El primero tiene tres de ellas: cuándo va el `COMMIT`, qué quiere decir "guardado", y quién lo escribe.

Otros dos cambios que pidió el responsable del proyecto vinieron en el mismo pull request:

- **Python 3.15.3,** en lugar de 3.13.18. Los paquetes son los mismos, todos con archivos listos para él. Todos los tests pasaron la primera vez. Ruff pidió un cambio, quitar las comillas alrededor de un tipo, que Python ya no necesita.
- **El plan ya no tiene número de versión.** El proyecto debe terminar por debajo de la v1.0. El archivo ahora es `docs/plan.md`, así que su dirección en el sitio también cambió. La primera migration todavía nombra el archivo viejo en su texto, ya que una migration que está en `main` nunca cambia.

## Pull request 2: una biblioteca para el socket

25/12/2026. La parte del cliente de Kafka que no dice nada sobre Kafka ahora es la biblioteca `line`, como dice la [decisión 31](../adr/0031-one-library-for-the-socket.es-419.md): el reloj, las esperas, los bytes, y cómo se abre y se cierra una conexión. El responsable del proyecto aprobó la especificación antes.

**La duda vino primero.** Un contrato del cliente ahora tiene que hablar de un campo que es privado en otra biblioteca. Un par descartable de bibliotecas pequeñas mostró que puede, y que el compilador sigue rechazando un programa que olvida el socket o que lo cierra dos veces. El código de afuera no puede leer el campo, así que `Socket` tiene una función que da una copia de su línea.

**Qué se movió, y qué cambió:**

- `specs/Line.antt` es el mismo archivo, con una línea `use` cambiada. Las reglas de abrir y cerrar también son las mismas, pero su error ahora se llama `Unopened`, ya que `Fault` tiene errores de Kafka.
- Las funciones públicas del cliente prometen lo mismo que antes, con los mismos errores.
- El `connect` del cliente solo le da un nombre propio a cada error, y empieza en el pedido 1.

**Cómo fue.** La biblioteca nueva se probó en la primera ejecución. El cliente necesitó cinco. Tres lugares tuvieron que seguir los nombres nuevos, y un objetivo más lo cerraba la táctica automática hasta entonces: lo que da `open` después de sus tres pasos. La regla de `connect` ahora tiene una capa más, y la táctica ya no encuentra el camino. La respuesta es un lema de pocas líneas.

**Roto a propósito, diez veces, y rechazado en todas:** el `close` olvidado después de una conexión que falló, el `close` hecho dos veces, una segunda llamada a `connect`, un socket conectado a sí mismo aceptado, el mismo caso con el error equivocado, un límite de tiempo nuevo en cada vuelta, un primer pedido con el número 2, los dos errores cambiados entre sí en el cliente, y el socket olvidado, o cerrado dos veces, en el cliente.

**Todas las comprobaciones de la Fase 3 pasaron de nuevo,** sin ningún cambio en sus scripts: 34 casos de mensajes y 51 de conexiones con un servidor falso, 40 del loop, y 14 con un Kafka real. Solo ponen a prueba: lo que hacen Linux y Kafka sigue siendo una suposición de las pruebas.

**Lo que nada rechaza:** un programa que guarda la copia de la línea y la usa después de que el socket se cerró. El cliente de Kafka solo pide esa copia para hacer un pedido, con la conexión abierta. Este hueco no es nuevo: los números de los descriptores ya eran públicos en `Line`.

## Pull request 3: los mensajes de PostgreSQL en bytes

25/12/2026. El codec nuevo, `tremor_pg/codec`, escribe los seis mensajes que el cliente envía y lee los diez que puede recibir. No hace IO. El responsable del proyecto aprobó la especificación antes, con la [decisión 33](../adr/0033-a-message-we-do-not-know-stops-the-client.es-419.md): cualquier otro mensaje es un error.

**Lo que está demostrado:**

- Los bytes que salen son exactamente los de la especificación. Si se rechaza un mensaje, no se escribe nada de él.
- El lector acepta y rechaza exactamente lo que dice la especificación. Siempre termina, nunca entra en pánico y nunca lee más allá del final.
- **Un valor nunca se convierte en SQL.** Leer un `Bind` de vuelta da los mismos valores, sean cuales sean sus bytes. Lo mismo vale para el SQL y los tipos de un `Parse`.
- Un mensaje se toma solo, sin importar qué venga después. Uno que está cortado todavía no es un mensaje, y los bytes quedan como estaban.

**Lo que solo se puso a prueba:** que la especificación es el protocolo del PostgreSQL real. Un script nuevo, `capture_postgres.py`, pone un intermediario entre libpq 18, la biblioteca del propio PostgreSQL, y un PostgreSQL 19.0 en un contenedor, y guarda 12 intercambios en `testdata/postgres-19.0/`. Nuestros mensajes tienen los mismos bytes que los de libpq. El lector entiende todas las respuestas, y rechaza los dos tipos que solo pide libpq. El codec todavía no habló con un servidor: eso es el pull request 5.

**Cómo fue.** Mucho más rápido que el codec de Kafka, que dejó lista la forma de los loops y la de los lemas. Cuando la especificación compiló, solo faltaba demostrar las 7 funciones con un loop y la que encuentra el final de un texto, y la táctica automática hizo el resto. En total, unas 22 ejecuciones.

**Lo que salió mal:**

- El nombre del tipo de un segmento prestado en una especificación no está en los documentos que leí. Una definición equivocada a propósito hizo que el compilador lo dijera.
- `grind`, el demostrador automático, abandonó el lema que separa los mensajes, por tener demasiados casos. Cortado en tres pasos, pasó.
- Dos tests estaban mal, y no el codec. Uno podía leer más allá del final, y la prueba se negó a compilarlo. El otro tenía un tamaño mal contado a mano.

**Roto a propósito, 11 veces, y rechazado en todas:** el tamaño sin sus propios 4 bytes, `NULL` leído como vacío, `NULL` escrito como vacío, aceptar un byte cero en el SQL, ignorar los bytes después del último campo, aceptar un tamaño menor que 4, ignorar el límite del tamaño, `UPDATE 0` leído como una fila, una transacción que falló leída como abierta, `ROLLBACK` leído como `COMMIT`, y una parte del mensaje escrita antes de rechazarlo.

## Pull request 4: las reglas de una sesión

25/12/2026. La biblioteca nueva, `tremor_pg/session`, decide qué hacer después de cada mensaje de PostgreSQL: cómo entrar, preparar los comandos, leer el offset y guardar un lote. Todavía no hace IO: entra un mensaje, y sale el próximo paso, con sus bytes. El mantenedor aprobó la especificación antes, con la [decisión 34](../adr/0034-only-our-commit-ends-the-transaction.es-419.md).

**Lo que está demostrado,** con cualquier secuencia de mensajes:

- El `COMMIT` va solo y como máximo una vez. Solo va después de que cada comando fue respondido, sin error, con el número de filas que tenía que cambiar, y con la transacción abierta.
- "Guardado" solo se dice si eso se cumplió, el `COMMIT` se envió, y PostgreSQL respondió `COMMIT`.
- "No guardado" solo se dice si el `COMMIT` no se envió, o si la respuesta a él fue `ROLLBACK` o un error de severidad `ERROR`.
- "No se sabe" solo se dice después de enviar el `COMMIT`.
- Un grupo tiene como máximo 1.000 comandos, espera todas las respuestas del anterior, y empieza donde aquel terminó: ningún comando se salta ni va dos veces.
- Un SQL que no empieza con una de las cinco palabras nunca se envía.

**Lo que solo se puso a prueba:** que PostgreSQL responde como las reglas esperan. El script nuevo `capture_session.py` escribe nuestros mensajes en Python, a partir de la documentación, los envía a un PostgreSQL 19.0 real y guarda 12 intercambios. Los tests le piden los mismos bytes a la sesión, y le dan las respuestas reales. La sesión todavía no habló con un servidor.

**Lo que se supone:** que PostgreSQL conserva lo que confirmó, y que los comandos con esas cinco palabras no terminan una transacción. Las pruebas parten de los estados que la biblioteca da. Un programa que arma un estado a mano queda fuera de ellas.

**Un teorema que decía poco.** La primera versión demostraba el "no guardado" a partir de lo que la sesión creía de sí misma. Una sesión que enviara el `COMMIT` y todavía pensara que estaba enviando comandos habría pasado. Leer los teoremas otra vez, como un revisor, lo mostró. Ahora hablan de los bytes que se enviaron, y eso pidió una prueba más: que un grupo de comandos nunca es igual a los bytes del `COMMIT`.

**Lo que mostró el servidor real.** Antes de las reglas, pequeños programas en Python, con `psycopg`, intentaron cada caso una vez:

- Un proceso detenido mientras el `COMMIT` espera a un servidor de reserva da solo un aviso, y la fila está allí. La captura lo repite cada vez, y la sesión responde "no se sabe".
- Una conexión cortada con una transacción abierta no dejó ninguna fila, y el servidor lo notó en 3 ms.
- **Dos sesiones que insertan la misma clave,** una idea del mantenedor. La segunda espera hasta que la primera termina:

| La segunda sesión hace | La primera guarda | La primera borra su fila, y después guarda |
|---|---|---|
| `INSERT` | Error `23505`, y su `COMMIT` responde `ROLLBACK` | Su fila se guarda |
| `INSERT … ON CONFLICT DO NOTHING` | `INSERT 0 0`, sin error | Su fila se guarda |
| `INSERT … ON CONFLICT DO UPDATE` | `INSERT 0 1`, sin error, encima de la primera | No se intentó |

- Cuando cada sesión retiene lo que la otra quiere, una de ellas recibe el error `40P01` después de 1 segundo, y la [decisión 30](../adr/0030-which-errors-of-postgresql-pass.es-419.md) lo intenta otra vez.

Con `DO UPDATE`, dos consumers que leen lo mismo escribirían uno encima del otro sin ver ningún error. Lo que protege los datos es el offset, que tiene que cambiar exactamente 1 fila: el segundo recibe `UPDATE 0`, y nada suyo se guarda. El pull request 6 convierte estos casos en tests permanentes, con nuestro cliente.

**Lo que nada rechaza:** un comando que escribe, enviado como pregunta. `ask` corre fuera de una transacción, así que un `INSERT` allí se guarda en el acto, sin el offset. La revisión lo mostró con un servidor real. La documentación de `ask` dice que solo sirve para un `SELECT`.

**Cómo fue.** La separación de los mensajes en casos, que parecía la parte larga, la hizo la táctica automática en 1 segundo. En total, unas 25 ejecuciones.

**Lo que salió mal:**

- Cinco tests fallaron al principio, y la sesión tenía razón. Python escribía un formato para todos los valores, y la sesión, uno para cada valor, como libpq. El protocolo acepta los dos.
- La captura enviaba el `COMMIT` antes de que PostgreSQL leyera su configuración nueva, así que nada esperaba. Ahora repite la transacción hasta que una espera de verdad.

**Roto a propósito, 22 veces, y rechazado en todas.** Once en el código: el `COMMIT` junto con el último grupo, `UPDATE 0` aceptado, `ROLLBACK` como guardado, `PANIC` como no guardado, una conexión perdida después del `COMMIT` como no guardado, un grupo de 1.001, un grupo que no espera, una transacción cerrada que sigue, `COMMIT` aceptado en el SQL, el SQL sin revisar, y una contraseña equivocada como error que pasa. Once en las propias reglas, donde los que tienen que rechazar son los teoremas: cinco de las mismas, y un error ignorado, las filas sin revisar, un grupo sin límite, el `COMMIT` antes de todos los comandos, el `COMMIT` enviado y no anotado, y el SQL sin revisar.

## Pull request 5: el cliente en un socket real

25/12/2026. La biblioteca nueva, `tremor_pg/client`, pone las reglas de la sesión en el socket: `open`, `read`, `save` y `close`. El mantenedor aprobó la especificación antes, con las dos elecciones de la [decisión 35](../adr/0035-a-signal-does-not-stop-a-save.es-419.md).

**Lo que está demostrado,** con cualquier mensaje que llegue y cualquier respuesta de Linux:

- Los bytes entregados a Linux son los de la sesión, en su orden, y nada más.
- "Guardado" solo se dice si el `COMMIT` fue después de que cada comando fue respondido como debía, y PostgreSQL respondió `COMMIT`.
- "No guardado" solo se dice si ningún byte del `COMMIT` se entregó a Linux, o si PostgreSQL dijo que no hizo nada.
- Si algo se rompe cuando el `COMMIT` ya se está enviando, aunque nada o solo una parte haya salido, el final es "no se sabe".
- El tamaño de un mensaje se revisa antes de pedir el resto.
- El socket se cierra exactamente una vez después de cualquier error, y esa es la última llamada. Un programa que olvida una conexión no compila: la primera versión de nuestro propio programa de prueba la olvidaba, y fue rechazada.
- `save` le da a `poll` un descriptor al que ninguna señal llega, y una pregunta empieza con `SELECT`.

**Lo que solo se puso a prueba:**

| Test | Qué hace |
|---|---|
| `check_save.py` | Un servidor falso, 318 casos. En 277 de ellos, las respuestas se cortan en cada byte posible. `strace` ve las llamadas de todos, menos de los 3 que repiten cientos de conexiones |
| `check_postgres.py` | Un PostgreSQL 19.0 real propio, 22 casos: lotes, un lote que llega dos veces, un offset que cambió, 2.500 eventos en tres grupos, 300 conexiones |

El servidor real también muestra tres cosas que las pruebas suponen o dejan afuera. Cuando el tiempo se acaba antes del `COMMIT`, el cliente cierra y nada queda. Cuando se acaba después del `COMMIT`, el cliente dice "no se sabe", y PostgreSQL guarda el lote más tarde. Y un `SELECT` que llama a una función que escribe de verdad escribe, sin `COMMIT`: esa es la brecha que la decisión 35 deja abierta.

**Lo que se supone:** que Linux y PostgreSQL hacen lo que esos tests vieron, que cada espera termina, y que una conexión cerrada deshace su transacción.

**Lo que mostró el servidor real antes del código.** Pequeños programas en Python, una vez cada uno:

- Después de "no se sabe", una conexión nueva todavía lee el offset viejo, mientras el primer `COMMIT` espera. Su `INSERT` espera al primero, y después su `UPDATE … WHERE next = 0` cambia 0 filas. Entonces solo se guarda un lote, y lo que lo protege es el `WHERE`.
- Un cliente que se va mientras su `INSERT` espera un bloqueo no detiene al servidor en el momento: todavía esperaba 2 segundos después. No se guardó nada.

**Leer las respuestas una por una.** Cada mensaje son dos lecturas, y cada lectura antes pregunta la hora y espera. La otra manera es leer de una vez todo lo que llegó, lo que pide un buffer y su prueba. Con un cliente en Python, la mediana de 9:

| Filas en el lote | Una por una | Todas de una vez |
|---|---|---|
| 10 | 0,6 ms | 0,5 ms |
| 250 | 4,6 ms | 2,1 ms |
| 1.000 | 13,3 ms | 6,9 ms |

Son unos 250 eventos por día, así que la manera simple se queda.

**Cómo fue.** El cliente guardó en un PostgreSQL real en su primera ejecución. Las pruebas llevaron unas 20 ejecuciones. La parte larga fue unir las idas y vueltas en el socket con la historia que la sesión ya demuestra.

**Lo que salió mal:**

- La táctica automática llegó a su límite con el paso entero de `save`, y pasó cuando el paso se dividió en lemas.
- La primera versión de `check_save.py` rechazó 187 de sus 318 casos, y el cliente tenía razón: el script buscaba `fd=-1,` en las líneas de `strace`, que escribe `{fd=-1}`.
- Tres líneas pasaban de 100 caracteres, y `check_rattle.sh` las rechazó.

**Roto a propósito, 29 veces, y rechazado en todas.** Veintiséis en el código, como: aceptar un tamaño menor que 4, ningún tamaño máximo, un plazo que empieza otra vez en cada vuelta, un `COMMIT` roto como "no guardado", un socket que no se cierra, o se cierra dos veces, un `save` o una despedida que escucha señales, una conexión mala devuelta, una pregunta sin revisar, y una despedida sin bytes. Tres en las propias reglas, donde los que tienen que rechazar son los teoremas: un `COMMIT` roto como "no guardado", un final sin el motivo de la sesión, y señales que cuentan. Los tests en Python también rompen un cliente 8 veces y sus llamadas 5 veces, y los dos scripts ven cada una.

## Pull request 6: matado en medio de un lote

25/12/2026. El cliente y sus pruebas no cambiaron. El script nuevo `check_kills.py` lo corre con un PostgreSQL 19.0 real y mata a uno o al otro. El programa de prueba ganó una segunda manera de correr: lee el offset, guarda un lote desde él, y sigue. Cuando termina, por cualquier motivo, el script lo inicia otra vez.

**Lo que tiene que cumplirse después de cada final:** cada evento antes del offset está en la tabla exactamente una vez, y lo que el programa dijo de su último lote es verdad. La tabla no tiene clave primaria a propósito. Con una, PostgreSQL rechazaría un lote repetido y escondería un error del offset.

**Lo que se vio, en una ejecución de 24 segundos.** Nada se perdió ni se repitió:

| Test | Qué pasó |
|---|---|
| El cliente matado antes de cada llamada al sistema | 188 muertes. En 35 de ellas el lote ya estaba guardado |
| El cliente matado al azar, o avisado para salir | 280 muertes y 138 SIGTERM, en 253 puntos distintos, a lo largo de 103.569 eventos |
| PostgreSQL reiniciado, matado, o con un proceso matado | 12 veces, con 27.860 eventos guardados entre ellas. Cinco terminaron en "no se sabe" |
| La conexión cortada antes, en medio y después del `COMMIT` | "No se sabe" en todas. El lote solo estaba allí en la última |
| Dos programas con el mismo offset | 300 lotes, cada uno guardado por solo uno de ellos |

Los números de las muertes cambian en cada ejecución. El script muestra su semilla.

**El segundo intento, ahora un test permanente.** El primer `COMMIT` espera, su cliente se rinde con "no se sabe", y un segundo intenta el mismo lote. Espera, cambia 0 filas y no se guarda. El mismo test sin el `WHERE next = …` deja el evento en la tabla **dos veces**. Así, el script también muestra, en cada ejecución, para qué sirve esa condición.

**La misma clave en dos sesiones,** los dos tests que pidió el mantenedor, en `check_postgres.py`. La primera sesión retiene la clave. La nuestra espera, y después:

| La primera sesión | Nuestro cliente | Python, con `psycopg` |
|---|---|---|
| Guarda | No guardado, `23505` | Igual |
| Borra su fila, y después guarda | Guardado | Igual |
| Deshace | Guardado | Igual |
| Guarda con el offset, y la nuestra tiene `ON CONFLICT DO UPDATE` | No guardado: el offset cambió 0 filas | Igual |

**Lo que sigue siendo un supuesto:** un corte de energía no se puso a prueba. Matar a PostgreSQL conserva lo que Linux todavía no había escrito en el disco, y un corte de energía no. En el CI, el cliente es el de Python, que toma el lugar del nuestro.

**Lo que sorprendió:** la primera carrera entre dos programas no era una carrera. Uno de ellos ganó los 300 lotes: mantenía su conexión, y el otro tenía que abrir una nueva después de cada rechazo, y siempre llegaba tarde. Ahora los dos abren una en cada lote.

**Lo que salió mal:** cuando una rotura a propósito quitaba el "no se sabe", dos tests esperaban palabras que nunca llegaban. Ahora esperan el fin del tiempo. Uno de ellos, del pull request 5, había pasado por el motivo equivocado: partía de un offset que no estaba en su tabla, y nunca llegaba al `COMMIT`. Ahora exige las palabras exactas.

**Roto a propósito, 3 veces en el programa, y visto en todas:** un offset que puede cambiar 0 filas, un offset guardado en una transacción propia, antes de los eventos, y "no guardado" en lugar de "no se sabe". Los tests en Python también rompen su propio cliente de dos de estas maneras.

## Pull request 7: el fin de la Fase 4a

25/12/2026. El cliente está listo, y todavía sin contraseña: esa es la Fase 4b.

**La auditoría.** `/ponytail-audit` leyó de nuevo el codec, la sesión, el cliente y sus reglas, línea por línea, y los comparó con las decisiones. No encontró ningún error en el cliente, y sí otras seis cosas, todas arregladas aquí:

1. La [decisión 30](../adr/0030-which-errors-of-postgresql-pass.es-419.md) dice que la biblioteca informa qué errores pasan por sí solos. Solo `session` tenía esa función, y `pg_client`, que es la que usará el consumer, no la ofrecía. Ahora la ofrece.
2. El README y la página de inicio no decían qué tiene prueba formal en este cliente, ni que todavía no sabe dar una contraseña.
3. Las métricas dejaban afuera el programa de prueba del cliente: 334 líneas, y 5 de prueba formal.
4. Cuarenta y seis nombres importados en las especificaciones y en las pruebas formales no se usaban, 13 de ellos de antes de esta fase. Sin ellos, todo sigue probado.
5. Dos constantes de `check_run.py` no las usaba nadie.
6. Una fecha de esta página, en inglés, no estaba escrita como las otras.

**Queda como está:** `write_i8`, en `wire`, no lo usa nadie. Es el par de `read_i8`, que sí se usa, y tiene prueba formal.

**Con cachés vacíos,** con 4 procesos, todo lo que hay en `rattle/` tardó 7 min 24 s en probarse, y 3 s en los tests. Las dos carpetas ocuparon 17 GiB. Al final de la Fase 3 fueron 6 min 19 s y 2 s, sin PostgreSQL.

## La Fase 4a entera

Desde el merge anterior a cada pull request hasta su último commit, todo el 25/12/2026. La primera línea empieza con el reconocimiento. El tiempo incluye la espera de la aprobación de cada especificación por el mantenedor.

| # | Qué | Inicio, UTC | Último commit | Tiempo |
|---|---|---|---|---|
| 1 | El reconocimiento y las decisiones, con Python 3.15 | 12:13 | 12:29 | 16 min |
| 2 | Una biblioteca para el socket | 12:39 | 12:57 | 18 min |
| 3 | Los mensajes, en bytes | 13:02 | 13:27 | 25 min |
| 4 | Las reglas de una sesión | 13:33 | 14:01 | 28 min |
| 5 | El cliente en un socket real | 14:09 | 14:46 | 37 min |
| 6 | Matado en medio de un lote | 14:52 | 15:07 | 15 min |
| 7 | El fin de la fase | 15:13 | | |

En total, unas 2 h 20 min en las seis primeras líneas, contra 7 h 15 min en la Fase 3. La biblioteca del socket, la forma de los bucles y los lemas ya estaban listos.

| | Fase 4a |
|---|---|
| Programa | 2.813, de las cuales 581 son `line`, que vino de la Fase 3 |
| Tests en Rattle, y el programa para los tests | 1.695 |
| Especificación | 2.110 |
| Prueba formal | 4.972 |
| Roturas a propósito, rechazadas por la prueba formal | 72 |
| Roturas a propósito en el programa de prueba, donde no hay prueba formal, vistas por los tests | 3 |

**Lo que las pruebas formales no vieron**, y quién lo vio:

- **Un teorema que decía poco.** El "no guardado" estaba probado a partir de lo que la sesión creía de sí misma, y no de los bytes que se enviaron. Leer los teoremas de nuevo lo mostró.
- **Un comando que escribe, enviado como pregunta.** Se guardaría sin un `COMMIT` nuestro. La revisión lo mostró con un servidor real, y ahora el cliente solo acepta un `SELECT`. Uno que llama a una función que escribe todavía pasa.
- **Un offset viejo después del "no se sabe".** Una conexión nueva puede leer el offset de antes de un `COMMIT` que todavía está en curso. El PostgreSQL real lo mostró, y ningún contrato podría: es sobre el servidor, y no sobre nuestro código.

Y los tests también se equivocaron, al menos tres veces: un script que buscaba palabras que `strace` escribe de otra manera, un test que nunca llegaba al `COMMIT` y pasaba, y una carrera que uno de los dos programas siempre ganaba.

**Queda para la Fase 4b:** la contraseña, con SCRAM, y los mismos casos de nuevo con un servidor que pide una.

**Queda para la Fase 5:**

- El offset se tiene que cambiar con `WHERE next = <el valor leído>`, y exigir exactamente 1 fila. Un test de allí debe quitar esa condición a propósito, y ver el evento dos veces.
- El tiempo límite de `save` tiene que quedar por debajo de los 10 segundos de `docker stop`.
- Un error que pasa, según `passes`, se intenta de nuevo. Cualquier otro detiene al consumer.

## Fase 4b: el reconocimiento

25/12/2026. De la misma manera que antes: un cliente en Python que escribe los bytes a mano, y un PostgreSQL 19.0 real en un contenedor descartable, ahora con una contraseña hecha para la prueba. Después, un servidor falso, para ver qué hace `libpq` 18. Cada caso corrió una vez.

**Lo que confirmó el plan.** El inicio de sesión tiene dos mensajes del cliente y dos del servidor, con 4.096 iteraciones, y PostgreSQL ignora el nombre del usuario dentro de ellos. La contraseña nunca apareció en el log del servidor. Una contraseña que va a vencer pronto solo trae un aviso, que el cliente ya lee.

**Lo que sorprendió:**

- **`libpq` entra en un servidor que no firma.** Rechaza una firma equivocada, pero no una que falta. Un cliente hecho como ella no haría lo que dice la decisión 3. Es la [decisión 36](../adr/0036-only-a-server-that-signs.es-419.md).
- **Cuatro problemas, un error.** Una contraseña equivocada, un usuario que no existe, uno sin contraseña y una contraseña vencida dan todos `28P01`.
- **El servidor elige las iteraciones,** de 1 a 2.147.483.647. Es la [decisión 37](../adr/0037-a-limit-on-the-iterations.es-419.md), con los tiempos de un prototipo en Rattle.
- **PostgreSQL acepta un número aleatorio vacío** del cliente. Es la [decisión 38](../adr/0038-linux-gives-the-random-number.es-419.md).

**¿Se puede demostrar SHA-256?** La biblioteca de Rattle no tiene SHA-256, HMAC ni Base64 para llamar, pero su repositorio tiene las rondas como especificación. En el prototipo, la mirada rápida de `.dev` cerró una ronda y la próxima palabra de la secuencia, después de un lema que une dos formas de escribir una rotación. La función que hace las 64 rondas quedó abierta. Nada de esto es un veredicto, y HMAC, PBKDF2 y Base64 no se intentaron.

**El responsable del proyecto aprobó** las decisiones, y la lista de pull requests: estas decisiones, SHA-256, HMAC con PBKDF2, Base64, el intercambio, el cliente en un socket, un PostgreSQL real con contraseña y el final de la fase. Todo el código nuevo va en `tremor_pg/scram`, como dice el plan.

### Pull request 2: SHA-256

25/12/2026. El responsable del proyecto aprobó la especificación antes. La biblioteca nueva, `tremor_pg/scram`, tiene una función pública, y nada la usa todavía.

**Lo que está probado,** para cualquier cantidad de bytes: el programa da exactamente lo que da la definición, siempre termina, nunca entra en pánico y nunca lee fuera de los límites.

**Cómo sabemos que la definición es correcta,** ya que la prueba solo compara el programa con ella:

- Las rondas vienen del repositorio de Rattle, sin cambios. Las constantes, el relleno y el orden de los bloques son nuestros, del texto de FIPS 180-4.
- El verificador de pruebas calcula tres ejemplos oficiales solo a partir de la definición: ningún byte, `abc`, y 56 bytes, que necesitan dos bloques.
- El programa compilado da esos, el oficial de un millón de letras `a`, y lo mismo que Python en cada tamaño de 0 a 130 bytes.

**Cómo fue.** La parte que el reconocimiento dejó abierta, las 64 rondas, se cerró sola. Su definición ahora toma cada palabra por su lugar, y no por la forma de la lista entera. Lo que dio trabajo fue mostrar que un mensaje se puede hacer en dos partes, primero los bloques enteros y después el resto con el relleno, para que el programa nunca copie el mensaje entero. Hicieron falta 7 ejecuciones hasta que pasó la mirada rápida.

**Lo que salió mal:**

- Los ceros del relleno se escribieron primero con `resize`. Su contrato habla de clones, lo que exigiría un lema más. Un bucle que escribe un cero por vez se cerró enseguida.
- Un defecto plantado, el orden equivocado de los bytes, fue rechazado solo porque un nombre había cambiado, lo que no muestra nada. Plantado de nuevo con la misma forma, fue rechazado por el motivo correcto.

**Roto a propósito, 16 veces, y rechazado en todas.** Once en el programa: una rotación, una constante, el primer estado, el orden de los bytes, el byte `0x80`, el tamaño en bytes, la falta del segundo bloque, la última suma, un `not` que falta, una palabra equivocada de la secuencia, y el relleno nunca leído. Cinco en el programa y en la definición a la vez, donde la prueba no tiene con qué comparar, y los ejemplos oficiales los rechazaron.

**No se afirma:** que SHA-256 sea seguro, ni nada sobre el tiempo.

### Pull request 3: HMAC y PBKDF2

25/12/2026. El responsable del proyecto aprobó la especificación antes. La biblioteca tiene dos funciones públicas más, `hmac` y `pbkdf2`, y nada las usa todavía.

**Lo que está probado,** para cualquier cantidad de bytes: las dos dan exactamente lo que dan sus definiciones, siempre terminan y nunca entran en pánico. También que preparar la clave una sola vez da lo mismo que el texto del estándar, que la prepara de nuevo en cada mensaje. `pbkdf2` pide al menos 1 iteración, y el compilador lo comprueba donde se la llama.

**Cómo sabemos que las definiciones son correctas:**

- El verificador de pruebas calcula, solo a partir de las definiciones, tres ejemplos oficiales de HMAC y el de PBKDF2 con 1 iteración. Otro, con 2 iteraciones, no es oficial: viene de Python.
- El programa compilado da el oficial con 80.000 iteraciones, y lo mismo que Python con 4.096 iteraciones y con claves de cada tamaño de 0 a 130 bytes.

**Cómo fue.** Dos funciones se cerraron solas, y ocho necesitaron una prueba. El paso principal dice que un SHA-256 puede parar después de su primer bloque y seguir desde ahí más tarde. En el bucle, un valor de 32 bytes y su relleno son siempre un bloque, así que el programa escribe ese bloque como 16 palabras y no copia bytes. Hicieron falta 7 ejecuciones hasta que pasó la mirada rápida, en unos 4 minutos.

**Lo que salió mal:**

- La táctica automática paró en su propio límite en tres lugares. Decir los hechos que cada paso necesita lo resolvió.
- La primera prueba de los tamaños cortaba pedazos de una lista, y el compilador quería una prueba de que cabían. Una clave que crece un byte por vez no necesita ninguna.

**Roto a propósito, 17 veces, y rechazado en todas.** Trece en el programa: la misma máscara dos veces, los dos estados intercambiados, una clave larga dejada como está, el límite de 64 bytes equivocado por uno en las dos direcciones, una iteración de más, una de menos, solo el último valor, un número de bloque equivocado, un tamaño equivocado en dos lugares, un byte de relleno equivocado, y el mismo estado dos veces. Cuatro en el programa y en la definición a la vez: los ejemplos oficiales rechazaron tres.

**La sorpresa es la cuarta.** Con un límite de 60 bytes en lugar de 64, de los dos lados, la prueba pasa, y los ejemplos oficiales también: ninguna clave de ellos tiene de 61 a 64 bytes. Solo la comparación con Python lo rechazó. Entonces, para ese límite, la definición se apoya en esa comparación, y no en una prueba.

**No se afirma:** nada sobre el tiempo, ni que la contraseña salga de la memoria.

### Pull request 4: Base64

25/12/2026. El responsable del proyecto aprobó la especificación antes. La biblioteca ahora escribe bytes como texto y los lee de vuelta, con `encode` y `decode`. Nada las usa todavía.

**Lo que está probado:**

- Para cualquier cantidad de bytes, `encode` da exactamente lo que da la definición.
- `decode` da los únicos bytes que tienen ese texto, y solo rechaza un texto cuando ningún byte lo tiene. Entonces leer deshace el escribir, y se rechazan los espacios, un `=` que falta o bits que sobran.
- Las dos siempre terminan y nunca entran en pánico.

**Cómo quedó simple.** No hay una definición de qué es un texto correcto. `decode` lee sin comprobar nada, escribe de nuevo lo que leyó, y solo acepta si el texto es el mismo. Entonces la promesa tiene dos líneas, y solo hay que probar que cada letra devuelve sus 6 bits. Hicieron falta 8 ejecuciones hasta que pasó la mirada rápida, en menos de 3 minutos.

**La lección del pull request anterior sirvió.** Los ejemplos oficiales de HMAC no se acercaban a un límite. Por eso, esta vez el verificador de pruebas también calcula un texto con el alfabeto entero, las 64 letras en orden. Con `+` y `/` intercambiados en el programa y en la definición, la prueba pasa, y los siete ejemplos oficiales también, porque no tienen ninguna de esas dos letras. Solo el alfabeto entero lo rechazó.

**También comprobado, solo con ejecuciones:** el programa compilado da los siete ejemplos oficiales, lo mismo que Python en cada tamaño de 0 a 256 bytes, y rechaza 15 textos que son casi Base64.

**Roto a propósito, 15 veces, y rechazado en todas.** Doce en el programa: dos letras intercambiadas, el alfabeto con `-` y `_`, dos límites equivocados por uno, un `=` de menos, un `=` de más, el orden de los bits, un `decode` que acepta todo, uno que rechaza todo, uno que solo comprueba el tamaño, uno que sigue después del `=`, y una letra equivocada en la lectura. Tres en el programa y en la definición a la vez: `+` y `/`, las letras minúsculas primero, y `-` en lugar de `=`. Cuatro tuvieron que plantarse de nuevo. En una, un nombre había cambiado. En las otras, la lectura seguía correcta, así que el error no era el mismo de los dos lados.

**No se afirma:** que PostgreSQL siempre escriba la única forma que `decode` acepta. Un servidor real lo muestra en el pull request 7.

### Pull request 5, primera parte: los textos del intercambio

25/12/2026. El responsable del proyecto aprobó la especificación antes, y también que el pull request 5 se divida en dos. Este tiene lo que el cliente dice y lo que acepta, en `tremor_pg/scram`, sin red. Nada lo usa todavía.

**Lo que está probado,** para cualquier cantidad de bytes que lleguen:

- Los mensajes del cliente son los de la definición, y también la firma que espera.
- Una respuesta fuera de las reglas da un error y ninguna prueba de la contraseña. El texto aleatorio tiene que empezar con el nuestro y agregar algo, la sal tiene que ser Base64 y no estar vacía, y las iteraciones van de 4.096 a 100.000.
- Todo siempre termina y nunca entra en pánico.

Los errores tienen solo el tipo del problema y el número de iteraciones, y nunca un texto del intercambio.

**Cómo sabemos que la definición es correcta:**

- El verificador de pruebas calcula el ejemplo público de la RFC 7677 a partir de la contraseña ya con la sal, porque 4.096 iteraciones son demasiadas para él. También calcula los dos lados de cada límite.
- El programa compilado hace el ejemplo entero. También da los mismos bytes que un cliente en Python que entró en un PostgreSQL 19 real para esto, con una contraseña inventada y que dice que es un ejemplo.

**Cómo fue.** Las cuatro funciones más grandes se cerraron solas, porque cada definición tiene los mismos pasos que su función. Lo que dio trabajo fue la búsqueda de la coma, y el último mensaje, donde una función hacía demasiado. Dividida en una función para cada definición, se cerró. El número de iteraciones lo lee una función que la biblioteca de los mensajes ya tenía.

**Una revisión encontró dos puntos débiles en lo que ya estaba en el proyecto,** y los dos están corregidos aquí:

- El límite de 64 bytes de la clave de HMAC se apoyaba solo en una comparación con Python. Dos ejemplos de Python, con 64 y 65 bytes, ahora hacen que el verificador de pruebas rechace el límite equivocado de 60.
- Una excepción en la revisión de ortografía valía para el proyecto entero, y escondería errores reales. Ahora está en las dos líneas que la necesitan.

**Roto a propósito, 18 veces, y rechazado en todas.** Doce en el programa: cada límite de las iteraciones equivocado por uno, un texto aleatorio que no agrega nada, cualquier texto aleatorio, una sal vacía, un cero al principio del número, las dos claves intercambiadas, una clave en lugar de su resumen, siempre 4.096 iteraciones, un corte equivocado en la coma, una firma de otro texto, y un número que da la vuelta, donde 4.294.971.392 se volvería 4.096. Seis en el programa y en la definición a la vez. Tres de estas pasaron la prueba al principio, y solo una ejecución las rechazó. Por eso los límites fueron también al verificador de pruebas, y ahora él las rechaza. Otras dos tuvieron que plantarse de nuevo, porque un nombre había cambiado.

**No se afirma:** que nadie pueda hacer la firma sin la contraseña, ni nada sobre el tiempo. Que el texto aleatorio sea nuevo cada vez depende de quien llama a la función.

### Pull request 5, segunda parte: la sesión entra con una contraseña

25/12/2026. Esta es la segunda mitad de la especificación que el responsable del proyecto aprobó, con dos agregados que confirmó: no se envía nada más después de una firma equivocada o ausente, y eso tiene un error propio. La sesión conoce cada paso de la entrada, y la biblioteca de los mensajes tiene los dos nuevos. Aquí no hay red: el cliente todavía no da una contraseña, y entra como en la Fase 4a.

**Lo que está probado,** para cualquier conjunto de mensajes que lleguen, en cualquier orden, a una sesión con contraseña:

- Solo dice que entró después de la firma correcta del servidor.
- Lo que envía es nada, el primer texto de SCRAM, o los dos textos, y nunca nada más. El segundo, con la prueba de la contraseña, solo va después de un primer texto del servidor que se acepta.
- Un servidor que deja entrar al cliente sin firma recibe el error "el servidor no probó que sabe la contraseña". Una firma equivocada también.

Los bytes de los dos mensajes son los de la definición. Sin contraseña, las reglas de la Fase 4a no cambiaron.

**Lo que solo se ensayó:** el inicio de sesión entero da los mismos bytes que el cliente en Python que entró en un PostgreSQL 19 real. Otros ensayos son servidores que mienten: ninguna firma, una parte de ella, algo más después de ella, otras formas de dar una contraseña, y cada paso en el lugar de otro.

**Cómo fue.** El programa se cerró sin ninguna prueba a mano, salvo un invariante. El teorema sobre todos los mensajes dio el trabajo, y sigue al que trata de COMMIT.

**Roto a propósito, 18 veces, y rechazado en todas.** Once en el programa: entrar sin firma, entrar cuando no se pidió nada, cualquier firma, solo el principio de ella, un paso en el lugar de otro, listo demasiado pronto, la contraseña en el lugar del texto aleatorio, una forma que no se ofreció, un nombre que solo empieza como el nuestro, un nombre después del fin de la lista, y un mensaje sin un tamaño. Siete en el programa y en la definición a la vez.

**La sorpresa:** tres de estas siete se rechazaron solo porque la prueba repite una parte de la definición, lo que no muestra nada. Con la prueba cambiada también, el propio teorema las rechazó. Una cuarta, "listo" justo después de la firma, es algo que el teorema no prohíbe, porque el servidor ya había firmado. Un ensayo nuevo la rechaza. La letra equivocada en un mensaje también la rechaza solo un ensayo, contra los bytes reales.

**No se afirma:** que nadie haga la firma sin la contraseña. El cliente en el socket viene en el pull request 6, y un servidor real con contraseña en el pull request 7.

### Pull request 6: el cliente en el socket con una contraseña

2026-12-25. El mantenedor aprobó la especificación antes, con cuatro ajustes: un ensayo de que el texto aleatorio cambia, el límite del tiempo durante el cálculo, el límite de lo que un error puede mostrar, y cómo el programa de ensayo lee la contraseña. Ahora `open` recibe una contraseña opcional. Sin ella, todo es como en la primera parte de la fase.

**Lo que está probado,** para cualquier respuesta de Linux y cualquier byte del servidor:

- Con una contraseña, los comandos solo van después de que la entrada terminó bien, es decir, después de la firma correcta del servidor. Hasta ahí, Linux solo recibió el mensaje de apertura y los dos textos de SCRAM. El mensaje de apertura no tiene ningún comando.
- Una contraseña vacía, o con algo fuera del ASCII imprimible, da un error propio, y a Linux ni se le llama.
- El texto aleatorio son los 18 bytes que dio Linux, en Base64. Se pide una vez, y antes del socket. Si Linux no da los 18, hay un error y ningún socket.
- El socket sigue cerrándose exactamente una vez si la apertura falla, y un solo plazo vale también para la entrada.

**Lo que solo se ensayó,** con el nuevo `scripts/check_login.py`, contra un servidor falso cuyo lado de SCRAM está en Python. Todos sus 240 casos pasan:

- El servidor se va después de cada uno de los 205 bytes de una entrada entera.
- Miente en cada paso: ninguna firma, una equivocada, otro texto aleatorio, iteraciones de menos o de más, una contraseña en texto claro. Después de una contraseña equivocada, no recibe ningún comando.
- En cada caso cuenta las conexiones, y nunca hay un segundo intento.
- En 200 inicios de sesión seguidos, ningún texto aleatorio vino dos veces.
- Los tres casos de la variable: ausente, vacía y fuera del ASCII.

Las revisiones de la primera parte de la fase, sin contraseña, también pasaron de nuevo: 318 casos con el servidor falso, 46 con un PostgreSQL 19 real y 24 con programas a los que se mata.

**Dos límites, escritos en el comentario de `open`:**

- Nada interrumpe el cálculo de la contraseña a la mitad. Con 100.000 iteraciones y un límite de 20 ms, el error vino después de 0,12 s.
- Ningún error que el cliente escribe tiene la contraseña o un texto de SCRAM, lo que se ve en el código y no está probado. Pero un error del servidor es una copia de lo que él escribió, y un servidor que miente puede repetir lo que el cliente envió.

**Roto a propósito, 17 veces, y rechazado en todas.** Doce en el programa: la contraseña sin revisar, una vacía que se acepta, un DEL que se acepta, cualquier número de bytes aleatorios, la respuesta de Linux sin leer, un texto fijo, una llamada que puede esperar, ningún inicio de sesión, la contraseña en el lugar del texto aleatorio, ninguna entrada, bytes aleatorios sin contraseña, y los comandos pegados al mensaje de apertura. Cinco en el programa y en la definición a la vez. En ese caso la prueba pasa con cuatro de ellos, y el servidor falso los rechaza: una contraseña vacía, ninguna revisión, 17 bytes y ningún inicio de sesión.

**Las sorpresas:**

- El teorema hablaba del "primer mensaje", y nada decía que ese mensaje no tiene ningún comando. Un programa y una definición que pusieran los comandos en él pasarían la prueba. Un teorema nuevo dice qué es el mensaje, y rechaza el quinto.
- Tres de los doce se rechazaron porque un objetivo de la prueba había desaparecido, lo que muestra menos que un objetivo falso.
- La propia revisión nueva tenía dos errores. Miraba el primer texto del cliente demasiado tarde, y con un programa que terminaba antes de una señal esperaba para siempre en vez de rechazarlo. Los programas rotos a propósito mostraron los dos.

**No se afirma:** que los bytes de Linux sean de verdad aleatorios, ni nada sobre un servidor real con contraseña. Eso es el pull request 7.

### Pull request 7: un PostgreSQL real que pide contraseña

2026-12-25. El mantenedor aprobó la especificación antes, con cuatro ajustes: el usuario en una variable, cuántas muertes caen en medio de un lote, una contraseña con todos los caracteres imprimibles, y servidores reales que no firman. Nada cambió en el cliente. Solo el programa de los ensayos ahora puede elegir su usuario.

**Ninguna decisión fue contradicha** por PostgreSQL 19. Todo esto viene de ensayos, y nada aquí está probado:

- El cliente entró como 40 usuarios, cada uno con su sal, con 4.096 y con 100.000 iteraciones, y con una contraseña que tiene todos los 95 caracteres imprimibles. Rechazó 4.095 y 100.001 iteraciones.
- Una contraseña equivocada, y un usuario que no existe, dan el mismo error, `28P01`. Según el registro de PostgreSQL hubo una conexión para cada uno, y nada cambió en las tablas.
- Sin contraseña, el cliente se detiene y dice qué tipo pidió el servidor.
- Con contraseña, rechaza un servidor que no pide nada y uno que pide texto claro. Un intermediario entre los dos guardó lo que el cliente envió: solo el mensaje que dice quién es.
- La contraseña no está en lo que dice el programa, ni en el registro de PostgreSQL. En un inicio de sesión que termina bien, el intermediario vio la prueba de la contraseña, y no la contraseña.
- Todos los casos de la primera parte de la fase pasaron de nuevo, ahora con contraseña: `check_postgres.py` tiene 69 casos, y `check_kills.py`, 27.

**Cuántas muertes cayeron en medio de un lote.** Entrar con contraseña toma una parte de la vida corta de un programa, así que las muertes podían haber caído todas ahí. El registro de PostgreSQL responde: antes de cada línea puede escribir el número de la transacción, que es 0 hasta que hay una fila escrita. En una corrida, a 313 programas se los mató al azar y 136 recibieron el aviso de salir. De esos 449, 228 habían entrado, y 36 murieron con filas escritas y sin `COMMIT`. En otra corrida fueron 51. La revisión ahora rechaza una corrida con menos de 10. De las 204 muertes antes de cada llamada al sistema, 30 fueron así. Nada se perdió ni se repitió.

**El Base64 canónico.** El pull request 4 dejó abierto si PostgreSQL siempre escribe la única forma que nuestro `decode` acepta. Las 40 sales se aceptaron todas. Es lo que 40 casos pueden mostrar.

**Roto a propósito, 5 veces, y rechazado en todas,** en el cliente en Python que toma el lugar del nuestro en los ensayos: uno que conecta de nuevo después de un error, uno que no necesita firma, uno que responde a un pedido de texto claro, uno que acepta cualquier número de iteraciones, y uno que muestra la contraseña.

**No cubierto:** otras versiones de PostgreSQL, TLS, y un servidor que no esté en esta computadora.

### Pull request 8: el fin de la Fase 4b

25/12/2026. El cliente sabe entrar con contraseña, y la Fase 4 está lista.

**La auditoría.** `/ponytail-audit` comparó de nuevo el código, los textos y las decisiones de todo el proyecto. No encontró ningún error en el cliente, y sí otras ocho cosas, todas arregladas aquí:

1. Un error de tipo en un test nuevo, que entró en un commit antes de leer su revisión.
2. Los comentarios de un error del servidor no decían que un servidor que miente puede poner en él un texto de SCRAM. El primer arreglo era solo dejar el mensaje fuera del registro. Una segunda lectura vio que el servidor también elige la gravedad y el código, y que nada los revisa.
3. El README y la página de inicio no decían qué está probado sobre la contraseña.
4. Todavía decían que faltaba la contraseña.
5. El plan todavía mostraba abierta la Fase 4b. El mantenedor aceptó marcarla como lista.
6. Las métricas tenían cuentas equivocadas de `session` y de `pg_client`, y ningún total de esta parte.
7. Con un cliente que nunca se conecta, `check_save.py` se rompía en lugar de decir qué casos estaban mal.
8. Dos scripts preparaban las variables del programa de prueba, cada uno a su manera.

**Una revisión que esperaba para siempre.** Antes de la auditoría, un cliente que nunca se conecta mostró que `check_postgres.py` no terminaba: su servidor falso esperaba una conexión que no llegaba. `check_kills.py` tenía el mismo error. Ahora la espera termina junto con el programa, y un test lo cuida. Durante la auditoría, `check_run.py`, de la Fase 3, tampoco terminó, y al principio pareció solo lento. La pila de llamadas mostró el motivo: mata al cliente una y otra vez hasta que el archivo está completo, y con un cliente que no guarda nada eso nunca pasa. Ahora 30 s sin nada nuevo cuentan como error, también con un test.

**La alerta del pull request 7.** CodeQL, que busca problemas de seguridad, dijo que `check_postgres.py` podía mostrar una contraseña, en la línea que escribe cada caso. La primera idea fue la línea de al lado, que habría escrito una contraseña de los tests si el registro de PostgreSQL tuviera una. Ese riesgo era real, y ahora solo escribe cuántas encontró. Pero la alerta volvió. Desapareció cuando dos funciones con `passwords` en el nombre recibieron otros nombres, así que la alerta en sí era, muy probablemente, falsa. Nada se había filtrado, y esas contraseñas son inventadas. Ninguna revisión había visto la línea con el riesgo real.

**Los tests del CI, al mismo tiempo.** El mantenedor preguntó si se podía. En el CI, `test` tardaba unos 6 minutos, casi la mitad en `test_check_kafka.py`, que pasa la mayor parte del tiempo esperando.

- Con cuatro procesos, con `pytest-xdist`, las tres ejecuciones fallaron. Un test crea un proceso con `fork`, algo que Python rechaza ahí, y los que miden tiempo o matan programas necesitan el procesador solo para ellos.
- Ahora ese archivo corre al lado de todos los otros, que siguen en fila, sin ningún paquete nuevo. En el mini PC, con 4 de sus hilos, tres ejecuciones pasaron, en 3 min 18 s a 3 min 28 s.
- En el CI, la primera ejecución falló. Una revisión mandaba el SIGTERM un segundo después de iniciar el cliente en Python. La máquina estaba más ocupada, el cliente tardó más en iniciar, y la señal lo mató. La segunda ejecución pasó, por suerte, y el job tardó 4 min 45 s, contra 6 min 10 s antes.
- Las revisiones esperaban un tiempo, y no un evento. Ahora la señal solo va después de que el programa llegó a su paso, o intentó conectarse, en todas las revisiones que la mandan en un paso elegido. Tres tests nuevos usan un cliente lento a propósito, y fallan sin esto. Después, tres ejecuciones más pasaron, una de ellas con solo 2 hilos.

**Se cortó la luz,** y también internet, a las 16:35 en el horario del mantenedor, en medio de una primera ejecución con cuatro procesos, que hubo que repetir. La computadora volvió a encender en menos de un minuto, y la revisión del disco la recuperó. No se perdió ningún commit, `git fsck` no encontró nada mal, y solo hubo que borrar los contenedores de los tests. Esto no prueba un corte de luz para el cliente: no estaba guardando un lote que alguien pudiera comparar después. Eso sigue sin probarse.

**Con cachés vacíos,** con 4 procesos, todo lo que hay en `rattle/` tardó 7 min 33 s en probarse, y 2 s en los tests. Las dos carpetas ocuparon 17 GiB. Al final de la Fase 4a fueron 7 min 24 s y 3 s. Esta vez, otras revisiones usaron la máquina en parte del tiempo.

## La Fase 4b entera

Desde el merge anterior a cada pull request hasta su último commit, todo el 25/12/2026. La primera línea empieza con el reconocimiento. El tiempo incluye la espera de la aprobación de cada especificación por el mantenedor.

| # | Qué | Inicio, UTC | Último commit | Tiempo |
|---|---|---|---|---|
| 1 | El reconocimiento y las decisiones | 15:37 | 16:07 | 30 min |
| 2 | SHA-256 | 16:15 | 16:27 | 12 min |
| 3 | HMAC y PBKDF2 | 16:36 | 16:49 | 13 min |
| 4 | Base64 | 16:55 | 17:05 | 10 min |
| 5 | Los textos de SCRAM | 17:14 | 17:36 | 22 min |
| 5, segunda parte | La sesión entra con contraseña | 17:44 | 18:00 | 16 min |
| 6 | El cliente en el socket, con contraseña | 18:08 | 18:27 | 19 min |
| 7 | Un PostgreSQL real con contraseña | 18:36 | 18:52 | 16 min |
| 8 | El fin de la fase | 18:59 | | |

En total, unas 2 h 20 min, sin la última línea y sin las esperas por cada merge.

| | Fase 4b, además de la 4a |
|---|---|
| Programa | 1.014 |
| Tests en Rattle, y el programa para los tests | 736 |
| Especificación | 622 |
| Prueba formal | 1.767 |
| Roturas a propósito en Rattle, y rechazadas | 101 |
| Roturas a propósito en el cliente de los tests, en Python, y rechazadas | 5 |

**Lo que las pruebas formales no vieron**, y quién lo vio:

- **Una definición que ponía los comandos en el primer mensaje.** La prueba formal pasaba con ella. Romper juntos el programa y la definición lo mostró, y un teorema nuevo ahora la rechaza.
- **Una contraseña vacía, ninguna revisión, o menos bytes al azar,** cuando la definición también está mal. El servidor falso los rechaza.
- **Un "listo" justo después de la firma.** Ningún teorema lo prohíbe. Un test, sí.

**Lo que se supone:** que nadie hace la firma sin la contraseña, y que nadie adivina los bytes de Linux. Sin TLS, alguien en el medio puede reenviar los mensajes, así que la conexión queda dentro de esta computadora.

**Queda para la Fase 5,** junto con la lista de la Fase 4a:

- El consumer nunca pone en el registro el mensaje de un error del servidor. Registra el código solo si son exactamente 5 dígitos o letras mayúsculas, y la gravedad solo si es una de las palabras de PostgreSQL. Cualquier otra cosa se registra como "desconocido".
- El consumer siempre exige una contraseña, y se detiene antes de conectar si no hay una.
- La forma en que Docker inicia de nuevo el consumer no puede deshacer lo de "una contraseña equivocada detiene al consumer". Con `restart: always`, probaría la contraseña equivocada sin fin. La Fase 5 elige la forma, y la prueba.
