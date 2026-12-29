# Diario de la Fase 6: los servidores MCP

[English](phase-6.md) · [Português (Brasil)](phase-6.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

28/12/2026, en un contenedor en la nube con 4 núcleos, Docker y sin el compilador de Rattle. Nada de esto fue demostrado.

**Las versiones del plan siguen valiendo.** `mcp` 2.4.1 y `modelcontextprotocol/go-sdk` 1.9.1 son las últimas estables. Se escribió un servidor con una tool con cada una, y recibió las mismas líneas por la entrada estándar. El de Python corrió en Python 3.15.3.

**El protocolo tiene dos formas.** La versión 2026-07-28 no tiene intercambio de apertura: cada pedido dice su versión. Las versiones hasta la 2025-11-25 empiezan con `initialize`. Las dos bibliotecas respondieron a las dos. Los tres servidores van a responder en la 2026-07-28 y en la 2025-11-25.

**Las dos bibliotecas no responden de la misma manera:**

| Qué se envió | Go | Python |
|---|---|---|
| Una tool que no existe | Un error del protocolo, `-32602` | Una respuesta de la tool, marcada como error |
| Una línea que no es JSON | Sale, con código 0 | No dice nada, y sigue |
| Varios pedidos en una línea | Los responde | No dice nada |
| Un error dentro de la tool | Su texto va al asistente | Solo va el nombre de la tool |

Python también aceptó el texto `"3"` como número. Así que cada servidor verifica los valores por su cuenta, y el contrato dice qué diferencias pueden quedar.

**Qué más se vio, solo leyendo:**

- El cliente de PostgreSQL en Rattle prepara una pregunta por conexión.
- El CI compara la carpeta `rattle/` entera con la imagen pública del consumer, así que hasta una carpeta que el consumer no usa pediría una imagen nueva.
- `tremor_mcp` puede tener 5 conexiones, y cada asistente abierto inicia un servidor propio.
- Ningún índice ayuda a una búsqueda por fecha o por magnitud.

El responsable del proyecto aprobó cinco decisiones: un [ensayo](../plan.es-419.md#un-ensayo-de-los-servidores-mcp) al final de la fase, las dos versiones del protocolo, una comparación de la imagen que deja fuera las carpetas nuevas, la región como una caja, y solo `earthquake` en los mayores y en los conteos. El [plan](../plan.es-419.md#tools-del-mcp) las tiene.

**No verificado:** qué versión del protocolo habla cada asistente, y cuánto tardan las consultas con el catálogo completo.

## El contrato, antes de cualquier servidor

28/12/2026. La [página del contrato](../mcp.es-419.md) dice qué reciben y qué responden los tres servidores, `testdata/mcp-v1/` tiene los ejemplos, y las decisiones son la [64](../adr/0064-postgresql-writes-the-answer.es-419.md), la [65](../adr/0065-each-server-checks-the-values.es-419.md) y la [66](../adr/0066-a-question-is-repeated-once.es-419.md). Un test ejecuta cada consulta en un PostgreSQL real, y compara la página con los ejemplos en los tres idiomas. Todavía no hay servidor, así que los valores equivocados solo están escritos: hoy nada los rechaza.

**Las consultas se midieron con el catálogo real.** El mantenedor envió el archivo del ensayo, y su SHA-256 es el del repositorio. Entró en un PostgreSQL propio con el lector y el validador del proyecto, pero sin Kafka y sin juntar los ID que cambió el USGS. El conteo fue el del ensayo: 4.762.990 eventos guardados, y 174.103 rechazados.

**El primer borrador habría fallado.** Un primer vistazo dijo que todo cabía en los 5 segundos, y tenía razón para una pregunta a la vez. La búsqueda en todo tardaba 1 segundo, y con el SQL que escribe el JSON pasó a 2. Cinco al mismo tiempo pasaban el límite. El plan de PostgreSQL mostró por qué: ejecutaba la búsqueda entera dos veces. El SQL final tarda 0,7 segundos, y la más lenta de cinco al mismo tiempo tardó 4,5.

**Lo que los ejemplos no dicen por sí solos:** sus respuestas vinieron de las consultas, y después se leyeron una por una. El ensayo compara con SQL escrito aparte.

## El servidor en Python

28/12/2026. El primer servidor está en [`python/src/tremor_mcp/`](../../python/src/tremor_mcp/main.py), y [`compare_mcp.py`](../../scripts/compare_mcp.py) es lo que va a comparar los tres. Hace cada una de las 107 preguntas en las dos versiones del protocolo, lee el log línea por línea, y corta y silencia la conexión con PostgreSQL. El servidor salió igual al contrato, en unos 30 segundos.

**Igual en el primer intento es un motivo para dudar.** Entonces el servidor recibió 8 defectos, uno a la vez: una contraseña en el log, ninguna repetición, un límite equivocado de días, y otros. La comparación notó todos.

**La biblioteca tiene más de lo que usa este servidor.** Trae un servidor web y otros paquetes, así que está en un grupo propio en `pyproject.toml`: la imagen del consumer no la recibe. Lo que ella escribiría en el log no sale, ya que tiene otro formato, y podría tener lo que envió el asistente.

**Con el catálogo entero** en este contenedor, tres preguntas a la vez recibieron cada una su respuesta, también con una de ellas cancelada en el medio. El servidor usó 93 MB de memoria en su pico.

**El contrato ganó tres detalles** que no tenía: qué dice el log cuando una respuesta es demasiado grande, cuando un evento no existe, y después de un error que nadie esperaba.

**No verificado:** un asistente real, y PostgreSQL en otra máquina que no sea la del servidor.

## El servidor en Go

28/12/2026. El segundo servidor está en [`go/internal/mcpserver/`](../../go/internal/mcpserver/server.go). Salió igual al contrato en la misma comparación, e igual al de Python. La primera vez se encontraron dos diferencias:

- **Después de una señal,** la biblioteca esperaba a que la pregunta terminara. Ahora el servidor sale de inmediato, también cuando nadie lee su respuesta.
- **`idempotentHint`,** que dice que llamar a una herramienta de nuevo no cambia nada más. La biblioteca en Go siempre lo escribe, y el contrato no lo tenía. Ahora el contrato dice que es verdadero, en las siete herramientas.

**Algunas líneas nunca llegan a la biblioteca.** La biblioteca en Go responde a varios pedidos en una línea, pone otro carácter en el lugar de lo que no es UTF-8, y sale después de una línea que no es JSON. El contrato dice que nada de esto puede preguntar algo a PostgreSQL. Entonces un pequeño lector nuestro solo deja pasar las líneas con un pedido bueno, de hasta 64 KiB cada una.

**El de Python no sigue esta regla en todo.** La búsqueda de estas líneas mostró que una línea que no es UTF-8, o que tiene más de 64 KiB, todavía se vuelve una pregunta a PostgreSQL. Los valores se verifican como siempre, así que nada peligroso pasa, pero no es lo que dice el contrato. La comparación tampoco lo ve todavía.

**El servidor recibió 12 defectos,** uno a la vez. Los tests en Go o la comparación notaron 11. En el último, dos preguntas usaban la conexión al mismo tiempo, y nada lo notó. Ahora lo nota un test.

**Con el catálogo entero** en este contenedor, y una de tres preguntas cancelada en el medio, llegaron las otras dos respuestas, y el servidor usó 13,5 MB de memoria en su pico.

**No verificado:** un asistente real, y PostgreSQL en otra máquina que no sea la del servidor.

## Una corrección en el de Python

28/12/2026. El servidor en Python ahora salta una línea que no es UTF-8, o que tiene más de 64 KiB, como dice el contrato. La comparación vino primero: sus líneas extrañas ahora tienen una pregunta buena adentro, y el log tiene que mostrar que PostgreSQL nunca la recibió. Notó los dos defectos en el de Python, y nada en el de Go.

**Por qué nadie lo vio antes:** las líneas extrañas de la primera comparación no pedían nada que pudiera llegar a PostgreSQL. Entonces solo mostraban que el servidor seguía.

**Más tarde, el mismo día, `NaN` también.** La sesión del JSON en Rattle notó que la biblioteca de Python acepta los valores `NaN` y también `Infinity`, que no son JSON. Una pregunta en una línea así llegaba a PostgreSQL, contra el contrato. Era una de las permitidas, con valores buenos. Ahora el servidor salta esas líneas. La comparación tiene una de ellas, y notó el defecto antes de la corrección. El de Go estaba bien.

## Las consultas empiezan con SELECT

28/12/2026. El cliente en Rattle solo acepta una pregunta que empieza con `SELECT`, y las ocho consultas del contrato empezaban con un comentario, seis de ellas con un `WITH` después. Se notó al preparar la sesión del cliente en Rattle, después de los servidores en Python y en Go. El `WITH` y el comentario pasaron adentro del `SELECT`, y la especificación en Rattle queda como estaba.

Con el catálogo entero, en la misma máquina de antes, las viejas y las nuevas dieron las mismas respuestas a 11 preguntas, con los dos modos que tiene PostgreSQL de planear. Los tiempos son los mismos, salvo el ruido: como máximo 26 ms más, en una pregunta de 209.

## El script del ensayo

28/12/2026, en el contenedor en la nube. `scripts/rehearse_mcp.py` hace la parte sin IA del [ensayo](../plan.es-419.md#un-ensayo-de-los-servidores-mcp), antes de que exista un servidor en Rattle. Esto no es el ensayo: ese tendrá los tres servidores, y solo sus números van a `measurements/`.

**Pregunta lo que un asistente preguntaría,** del mayor terremoto de la semana a los conteos de todos los tiempos, tres veces en cada versión del protocolo. La respuesta correcta viene de otro SQL, más simple, y el resto se calcula en Python. Después vienen todos los valores erróneos del contrato y las líneas extrañas. Por último, PostgreSQL se reinicia, se detiene, y se detiene en medio de una pregunta, con todos los servidores ahí.

**Con el catálogo entero, el de Python y el de Go pasaron:** 19 preguntas, todas correctas y con los mismos bytes en los dos, y las tablas como estaban. La respuesta más lenta tardó 1,1 segundos, con tests corriendo al lado. El de Go usó como máximo 17 MB de memoria, y el de Python, 93. Esos tiempos son de una máquina compartida, y no dicen cuál es el más rápido.

**Los errores estaban en el script:**

- Una respuesta errónea apagaba la comparación de los bytes. Un servidor que miente a propósito, en los tests, lo mostró.
- Tomaba una línea correcta del log por errónea. Si el servidor se conecta de nuevo mientras PostgreSQL todavía se está deteniendo, es el propio PostgreSQL el que lo rechaza, con el código `57P03`. La frase para el asistente es la misma.

**No verificado:** servidores en contenedores, cuya memoria el script no ve. Eso viene con sus imágenes.

## El cliente en Rattle, con varias preguntas

28/12/2026, en el mini PC. `open` recibe una lista de preguntas, y `read` elige una por su nombre ([decisión 67](../adr/0067-many-questions-by-their-names.es-419.md)). El mismo cliente sirve al consumer, así que las pruebas de este también cambiaron, y su imagen pública también cambia.

**Fue rápido.** De la primera línea de la especificación al build con todas las pruebas, tardó menos de 20 minutos. Las pruebas del socket, del login y de la transacción solo tuvieron que llevar un campo más. Ningún contrato quedó más débil.

**Lo que se trabó:**

- **Una lista que vive tanto como el programa.** La conexión del consumer guarda su lista, así que la lista no puede ser de la función que la abre. El compilador pidió `const_eval` en la regla del crate. Con eso, los hechos de la prueba cambiaron de lugar, y una prueba tuvo que decir el nombre de la lista de comandos.
- **Un lema que `grind` no encontró:** dos textos que el programa ve como los mismos son iguales. Por inducción, tomó pocas líneas.
- **Un error en el servidor falso,** y no en el cliente. Respondía por una pregunta menos de las que el cliente había preparado, y el cliente lo rechazó, como debía.

**El código se rompió a propósito, 13 veces,** como hacer siempre la primera pregunta, comparar solo el tamaño del nombre, o verificar solo la primera pregunta de la lista. Todas fueron rechazadas. Una de ellas, enviar el nombre que llegó antes de buscarlo, fue rechazada solo porque faltaba un campo en la prueba, así que vale menos como evidencia.

**Los bytes del consumer son los mismos.** Que su pregunta tiene el nombre `question`, y que ninguna otra sale, está probado. Que los comandos no cambiaron está verificado solo con tests: el programa de antes y el de ahora leyeron los mismos dos tópicos, y los 748.414 bytes que PostgreSQL recibió de cada uno fueron iguales. Los mensajes del login quedaron afuera, porque cambian cada vez.

**Con un PostgreSQL 19 real:** dos preguntas en cualquier orden y repetidas, también antes de un lote, un nombre que no existe, el nombre de un comando, y el error `42P05` para un nombre que viene dos veces.

**No verificado:** ocho preguntas a la vez, que vienen con el servidor.

## La lectura de JSON en Rattle

28/12/2026, en el mini PC. `rattle/json` convierte una línea en un valor, o dice que no es JSON ([decisión 68](../adr/0068-json-has-no-limit-of-depth.es-419.md)). No sabe nada de MCP, y no hace IO. Escribir JSON viene en otro pull request.

**La especificación tiene dos partes.** Una dice cómo se puede escribir JSON, con cada opción que deja la RFC, y sin ningún lector. La otra dice qué hace cada paso del programa. El código se prueba contra la segunda, y la segunda contra la primera, en los dos sentidos: lo que se leyó estaba escrito así, y lo que está escrito así se lee. La primera parte no cambió para que una prueba pasara.

**Lo que se trabó:**

- **Un valor dentro de un valor.** AnTT no acepta un tipo con una lista de sí mismo dentro. Los valores, los elementos de una lista y los nombres de un objeto pasaron a ser tres tipos que se usan entre sí.
- **Un bucle no tiene listas dentro de listas,** y la gramática sí. Lo que ayudó fue probarlo por cuántos pasos faltan, y no por la profundidad del valor.
- **El final de un `Vec`.** La especificación de un paso lo decía de otra manera que la biblioteca, y la prueba quedaba larga sin motivo. Con las palabras de la biblioteca, quedó corta.

**El código se rompió a propósito, 65 veces,** como un cero al comienzo de un número, una lista que termina con `}`, la mitad de un par, un límite de 128 listas, o `find` dando el primero de dos nombres. En 7 de ellas, la especificación de los pasos se rompió igual que el código, para que solo la gramática pudiera notarlo. Las 65 fueron rechazadas. Unas 20 valen menos como evidencia: la prueba dejó de encajar en el texto nuevo, lo que dice menos que una meta falsa.

**Con el JSON de Python:** 300.000 líneas al azar, un tercio de ellas buenas, dieron la misma respuesta y el mismo valor en los dos. El programa para eso fue descartable. Los 114 ejemplos de `testdata/json-v1.json` se escribieron a mano, y se quedan. En 11 de ellos, Python acepta lo que nosotros rechazamos, como `NaN` y la mitad de un par.

**El tiempo se duplica cuando la línea se duplica,** de 64 KiB a 8 MiB, en diez tipos de línea. Una línea de 64 KiB tardó como máximo 2 ms. La memoria fue como máximo de 48 bytes por cada byte de la línea, con una línea de solo `[`.

**Los errores estaban en lo que mide y en lo que rompe:** los primeros números de la memoria contaban parte de la memoria del programa en Python que lo iniciaba, y tres de los programas rotos no estaban rotos como debían. Todo eso se hizo de nuevo.

**La imagen del consumer sigue igual.** El CI ya no compara `rattle/json` con ella. Un test sigue todo lo que forma el consumer, y falla si llega ahí. Se lo vio fallar, con una dependencia falsa.

**No verificado:** un asistente real, y otras máquinas.

## Los tipos de lo que se lee de JSON

28/12/2026, en el mini PC. Escribir JSON necesita textos en UTF-8 y números que sean números, también cuando vienen de `read`. Ahora los tipos de `rattle/json` garantizan las dos cosas: un texto es una `String`, y un número tiene un tipo propio, con los bytes privados ([decisión 68](../adr/0068-json-has-no-limit-of-depth.es-419.md)).

**El riesgo era rechazar una línea buena.** `read` revisa cada texto al guardarlo, así que había que probar que esa revisión nunca falla en una línea en UTF-8. Una línea solo se corta en bytes ASCII, como las comillas y la barra invertida, y estos nunca quedan en medio de un carácter. La idea vino de quien mantiene el proyecto. La prueba llevó tres intentos, y está en `lemmas/Utf8.antt`. La forma en que se puede escribir JSON no cambió, y `read` sigue sin rechazar ninguna línea buena.

**Lo que se trabó:** un tipo nuestro dentro de un nodo le da al nodo un argumento más en la especificación. Un nombre corto lo resolvió, pero cambió muchas líneas de los lemas que no dicen nada nuevo.

**El script que rompía el código estaba mal.** Los 65 programas de la sección anterior fueron juzgados por un script que buscaba una línea que Bazel nunca imprime, así que nunca podría decir "aceptada". Una copia sin defecto lo mostró. Las 65 se hicieron de nuevo, sobre el mismo código. Ahora la respuesta viene del registro que Bazel graba para cada objetivo de compilación. Las copias sin defecto pasan por el mismo script y el mismo comando, y fueron aceptadas. Las 65 fueron rechazadas, así que el número sigue igual. Los motivos:

| | Las 65 | 14 nuevas, sobre los tipos |
|---|---|---|
| Una meta no se probó | 50 | 9 |
| La prueba solo dejó de encajar en el texto nuevo | 15 | 5 |
| El código no compiló | 0 | 0 |

La segunda línea vale menos como evidencia. La sección anterior decía unas 20, contadas a mano. Aquí decide una sola regla: cuenta como meta solo cuando el compilador dice que no se probó.

**Las otras bibliotecas no usaron ese script.** Cada una tuvo el suyo. En las salidas antiguas, los del cliente de Kafka y del consumer se vieron aprobando código. Para estas, está **no confirmado**, y nada se hizo de nuevo: `wire`, `crc32c`, `codec`, `line`, `pg_codec`, `session`, `pg_client`, `scram`, `log` y `event`.

**Dos errores más, vistos a tiempo:** la primera ronda de las 14 usó un código que no pasaba el build, y las primeras líneas al azar usaron el programa viejo. Las dos cosas se hicieron de nuevo.

**Con el JSON de Python:** 300.000 líneas al azar dieron la misma respuesta y el mismo valor. Los ejemplos ahora son 116, con dos sobre caracteres de 2 a 4 bytes.

**El tiempo, antes y después,** alternando los dos, con 1 MiB: un texto de solo `é` pasó de 3,0 a 3,6 ms, y una línea de solo `[` quedó en 32 ms. Con 8 MiB, el texto pasó de 22 a 30 ms. El tiempo sigue duplicándose con el tamaño. La mayor memoria sigue siendo de 48 bytes por cada byte de la línea.

## Las roturas antiguas, revisadas otra vez

28/12/2026, en el mini PC. La sección anterior dejó diez bibliotecas como **no confirmado**: nadie sabía si el script que las rompió podría decir "aceptada". Quien mantiene el proyecto pidió revisar esto antes de la escritura del JSON.

**Confirmadas por las salidas antiguas,** en las que el mismo script que rechazó las roturas también aceptó algún código:

- `log` y `event`: una copia sin defecto fue aceptada, en todas las rondas.
- `scram`, menos `base64`: el SHA-256 con un build del código correcto, el HMAC y el PBKDF2 con una rotura, y los mensajes del inicio de sesión con tres. En esas cuatro roturas, el código y la definición tenían el mismo error. La prueba las aceptó, y un test las rechazó.
- `session` y `pg_client`, solo en las roturas del inicio de sesión. Las del `COMMIT` usaron otro script, que nunca se vio aceptando nada.

El diario de la fase 2 dice que la prueba de `codec` aceptó un `Vec::with_capacity(count)` de 24 GiB. Fue un comando aparte, y no el script de sus otras roturas, así que no confirma nada sobre ellas.

**Hechas de nuevo:** 56 programas, en una copia fuera del repositorio, cada biblioteca con una copia sin defecto en el mismo camino. Las 8 copias sin defecto fueron aceptadas, y los 56 programas fueron rechazados:

| Biblioteca | Lo que se rompió | Una meta no se probó | La prueba solo dejó de encajar |
|---|---|---|---|
| `wire` | Un varint de más de 32 bits aceptado, el mayor de ellos rechazado, un byte de más o de menos, dos bytes cambiados, un número negativo errado por uno, y 128 en un solo byte | 7 | 0 |
| `crc32c` | Un comienzo equivocado, sin el complemento al final, un desplazamiento de 7, un índice módulo 255, un valor equivocado en la tabla, y los bytes cero saltados | 4 | 2 |
| `codec` | Un CRC equivocado aceptado, un byte que sobra después de los registros, dos límites de una cantidad, la compresión leída de 2 bits, el lote más pequeño rechazado, y un magic de 1 aceptado | 7 | 0 |
| `line` | El socket olvidado, o cerrado dos veces, un plazo que empieza otra vez, en dos lugares, o que se ve demasiado tarde, un socket conectado a sí mismo, y un mensaje cortado entregado como entero | 6 | 1 |
| `pg_codec` | Bytes que sobran después del texto, un tamaño de 3, dos límites errados por uno, dos puntos leídos como dígito, `ROLLBACK` leído como `COMMIT`, y una transacción que falló leída como abierta | 7 | 0 |
| `session` | Un `COMMIT` perdido como "no guardado", `ROLLBACK` como guardado, `UPDATE 0` aceptado, `PANIC` como "no guardado", una transacción que falló y continúa, una respuesta de más, cualquier firma del servidor aceptada, y la entrada sin firma | 8 | 0 |
| `scram` | Seis en `base64`, como un texto equivocado aceptado y todo texto rechazado, y la firma del servidor calculada con la clave equivocada | 6 | 1 |
| `pg_client` | "no se sabe" dicho como "no guardado", en tres lugares, "no guardado" dicho como guardado, una conexión usada otra vez cuando no se puede, un límite errado por uno, y una conversación sin plazo | 5 | 2 |
| En total | 56 programas, y ninguno falló solo por no compilar | 50 | 6 |

**Así que no se encontró ningún hueco en esas especificaciones.** Nada en `rattle/` cambió, y no hay imagen nueva.

**Lo que esto no dice:**

- Una meta sin prueba muestra que el build rechaza ese programa, y no que la meta es falsa. En `line`, dos roturas del plazo y el segundo `close` agregan una llamada, y las metas que quedan son las de esa llamada.
- Las otras roturas de los diarios de las fases 2 y 4 en esas bibliotecas no se hicieron de nuevo. Los números de las métricas son los de entonces.
- Los scripts de `client` y `consumer` ya se habían visto aprobando código, y no se revisaron ronda por ronda.

## Otro orden para los consumidores

28/12/2026. El PostgreSQL que el ensayo de la fase 5 dejó en el mini PC ya no existe, y el ensayo de los servidores MCP necesita sus tablas. Así que hay que cargar otra vez el catálogo entero, al final de esta fase. Quien mantiene el proyecto cambió el orden de las ejecuciones: antes era Go, Python y Rattle, y ahora es **Rattle, Python y Go**.

**Esto puede responder una pregunta de la fase 5.** PostgreSQL escribió el doble en el disco en la ejecución de Go, que también fue la primera. Si la primera escribe más otra vez, y es Rattle, la causa es el lugar en la fila. Si todavía es Go, la causa está en la forma en que pide. Es una ejecución de cada uno, así que muestra el camino, y no lo prueba. La imagen en Rattle también es más nueva que la de la fase 5.

La carga todavía no se hizo.

## La escritura de JSON en Rattle

28/12/2026, en el mini PC. Ahora `rattle/json` también escribe: crea valores, copia una parte de uno que se leyó, y escribe una línea ([decisión 69](../adr/0069-json-is-written-from-values.es-419.md)).

**Probado:** lo que da `write` es JSON del mismo valor, en UTF-8, según la misma gramática que sigue `read`. Esa gramática no cambió. Entonces `read` devuelve el valor. La línea no tiene ningún byte por debajo de 32. Los dígitos de un entero son los de ese entero. Ninguna función le pide nada a quien llama, y `write` no puede fallar.

**Lo que ayudó:** decir primero qué bytes escribe el programa, en una definición corta, y después probar dos cosas por separado: que el bucle los escribe, y que son JSON. El bucle tiene una pila de las listas que no terminaron, y lo que vale en cada vuelta es que los bytes hasta ahí, seguidos de los que faltan, son la línea completa. La biblioteca de Rattle ya escribe un entero en decimal, con prueba, así que nada de eso se escribió aquí.

**Lo que se trabó:** poco. Un test no pudo llevar su propia prueba de que `read` devuelve el valor, porque las pruebas de la biblioteca no pueden nombrar una función que solo existe en los tests. Esa prueba es un lema, `gets_back`, a partir de lo que prometen las dos funciones.

**La revisión de los comentarios encontró una promesa sin prueba:** el de `write` decía que no hay espacios fuera de los textos, y su contrato no lo decía. Ahora lo dice.

**El código se rompió a propósito 24 veces,** como unas comillas sin escape, un salto de línea en la línea, ninguna coma después de una lista, una lista que cuenta un nodo de más, o un entero sin el signo. Todas fueron rechazadas, y la copia sin defecto, en el mismo camino, fue aceptada:

| | 24 programas |
|---|---|
| Una meta no se probó | 23 |
| La prueba solo dejó de encajar en el texto nuevo | 1 |
| El código no compiló | 0 |

Una primera ronda tuvo 22, y en 3 de ellas la prueba solo dejó de encajar. Una era la del salto de línea al final. Se agregaron dos más, y todas se hicieron de nuevo con el código final.

**Con el JSON de Python:** 300.000 líneas al azar, unas 100.000 de ellas buenas, se leyeron, se copiaron y se escribieron. Python encontró el mismo valor en todas, y los bytes fueron los que él escribe. El programa para eso fue descartable. En los tests que quedan, cada ejemplo bueno de `testdata/json-v1.json` y las herramientas de los servidores MCP pasan por el mismo camino. Los enteros tienen tests para el cero y para los dos extremos de un `i64`.

**El tiempo y la memoria para escribir un texto de 1 MiB,** sin nada más pesado en marcha:

| El texto | La línea | Tiempo | Mayor memoria del programa |
|---|---|---|---|
| Solo `a` | 1 MiB | 2,5 ms | 3,5 MiB |
| Solo comillas | 2 MiB | 7,2 ms | 4,5 MiB |
| Solo caracteres de control | 6 MiB | 10,7 ms | 8,5 MiB |

El tiempo se duplica cuando el texto se duplica, de 512 KiB a 4 MiB.

**Los textos se mueven, y no se copian:** poner un valor dentro de 1.000 listas y objetos, uno después del otro, llevó cerca de 1,2 ms con un texto de 2 bytes, de 1 MiB y de 4 MiB. Los nodos sí se mueven en cada nivel, así que 3.000 niveles llevaron 8 ms, y no 4. Las respuestas del servidor tienen pocos niveles.

**No verificado:** un asistente de verdad, y otras máquinas.

## Lo que pide una línea, en Rattle

28/12/2026, en el mini PC. `rattle/tremor_mcp` recibe una línea del asistente y dice qué pide: una llamada a una herramienta, un pedido que la propia biblioteca responde, un error, o nada ([decisión 70](../adr/0070-which-error-comes-first.es-419.md)). No sabe nada de terremotos ni de herramientas, y no hace entrada ni salida. La escritura de las respuestas viene en el próximo pull request.

**La especificación es una tabla,** con una fila para cada decisión y los seis pasos de los errores. Habla del valor de la línea, y no dice cómo lo busca el programa.

**Probado:** cada línea recibe la decisión de su fila, y ninguna línea cabe en dos. Entonces el programa no puede elegir, y el orden de los errores es parte de la prueba. El `id`, el nombre y los argumentos que entrega son los de la línea. Una línea que no es JSON y una notificación no reciben nada. La conversación solo empieza con un `initialize` bueno. `decide` nunca entra en pánico, y siempre termina.

**Lo que se trabó:** poco. La parte más larga es el lema de que ningún mensaje tiene dos decisiones, con un caso para cada paso. Trata solo de la tabla, y no del programa.

**La prueba pasó pronto, así que hubo desconfianza.** El código y la tabla se rompieron a propósito:

| | 48 programas, con el código o la tabla equivocados |
|---|---|
| Una meta no se probó | 42 |
| La prueba solo dejó de encajar en el texto nuevo | 6 |
| El código no compiló | 0 |

Todos fueron rechazados, y la copia sin defecto, en el mismo camino, fue aceptada. Los 6 son una evidencia más débil: en todos ellos, solo se rompió la tabla, y el lema sobre ella dejó de encajar.

**Una prueba no ve una tabla equivocada de la misma manera que el programa.** Entonces 6 más tuvieron el mismo error en los dos, como una llamada antes de `initialize`, un nombre equivocado para las capacidades, o `1.5` como `id`. La prueba aceptó los 6, como se esperaba, y los tests rechazaron los 6.

**Los tests tienen líneas que este proyecto no escribió.** `scripts/capture_mcp.py` guarda lo que los clientes oficiales en Python y Go escriben en cada versión, con un pequeño programa en Go solo para eso. Las líneas fueron las mismas con nuestro servidor en Python y con el de Go. Otras 98 líneas, hechas a mano, tienen lo que ningún cliente escribe. El nombre del cliente en las líneas es `example`, y un test comprueba que no hay nada más ahí.

**En nuestro servidor en Go, un `id` de `1.5` se vuelve `1`, y uno de 2^63 se vuelve negativo.** Eso viene de la biblioteca oficial, y no se cambió.

**Un error en el trabajo:** la primera ronda de las roturas llevó 8 minutos, en un solo comando. La de las 6 llevó cerca de un minuto.

**No verificado:** un asistente de verdad, y una línea de muchos megabytes, cuyo límite es del servidor.

## Las respuestas de MCP, en Rattle

28/12/2026, en el mini PC. Ahora `rattle/tremor_mcp` también escribe las respuestas ([decisión 71](../adr/0071-an-answer-is-what-a-reader-finds.es-419.md)). El nombre del servidor, las instrucciones, las herramientas y el texto de cada respuesta vienen de quien usa la biblioteca.

**Probado:** toda respuesta tiene el `id` de su pedido, y lo que no tiene un `id` bueno, como una notificación, nunca recibe una. Cada error tiene el código de su motivo. Quien lee la respuesta de una herramienta encuentra los bytes que se entregaron. Cada respuesta es una línea, sin ningún byte por debajo de 32. Nada de lo que se probó sobre `decide` cambió.

**Lo que se trabó:** nada en las pruebas del programa, que pasaron a la primera. La especificación dice qué encuentra quien lee en cada nombre, y todos los nombres son fijos, así que el verificador solo tiene que calcular.

**Por eso el código se rompió a propósito 36 veces,** como un `id` perdido, `isError` en una respuesta buena, o los nombres de la versión nueva en una respuesta antigua. Todas fueron rechazadas, cada una por una meta que no se probó, y la copia sin defecto fue aceptada. 6 más tuvieron el mismo error en el código y en la especificación: la prueba aceptó las 6, como se esperaba, y los tests rechazaron las 6.

**Las respuestas de Go y de Python se capturaron,** con un PostgreSQL solo para ellas y las filas del contrato: 30 líneas en las dos versiones, una de ellas una notificación. Son iguales a las nuestras, menos en lo que el [contrato](../mcp.es-419.md) deja libre:

| Fuera de la comparación | Por qué |
|---|---|
| El nombre del servidor y su versión | Cada servidor tiene el suyo |
| `ttlMs` y `cacheScope` | Los elige la biblioteca de cada lenguaje. Go dice `public` y Python `private`, y Go los escribe también en la versión antigua |
| `supportedVersions`, y `supported` en `-32022` | Son las versiones que habla cada biblioteca: Go dice cinco, y Python una |
| `listChanged` | Python dice que su lista de herramientas no cambia, y Go no dice nada |
| `isError` cuando es falso | Python lo escribe, y Go no |
| El mensaje de un error del protocolo, y sus datos, menos `requested` | Solo el código es el mismo en los tres |
| La hora en `data_freshness` | A cada servidor se le preguntó en otro momento |

El orden de los nombres tampoco cuenta.

**Los modelos oficiales de Python aceptan todas nuestras respuestas,** las de arriba y las de las líneas hechas a mano. Para una llamada, la verificación general de la biblioteca también acepta una respuesta sin `content`, porque una llamada puede tener otro tipo de resultado. Un test que quita cada nombre mostró esto, y ahora cada respuesta pasa por el modelo exacto de su método.

**Un error en el trabajo:** el primer test pedía las herramientas como valores separados, y `rattle/json` no sabe separar una lista. El servidor las leerá de un archivo, así que ahora entrega la lista completa.

**No verificado:** un asistente de verdad. La biblioteca no revisa si las herramientas son lo que pide MCP.

## Lo que el servidor MCP en Rattle pregunta y dice

28/12/2026, en el mini PC. `rattle/mcp` tiene todo lo del servidor que no necesita IO: qué recibe cada herramienta, qué pregunta va a PostgreSQL y con qué valores, qué significa un error de PostgreSQL, las líneas del log y las configuraciones. La conexión, la entrada y la salida vienen en el próximo pull request.

**La especificación son las tablas del [contrato](../mcp.es-419.md),** y no dice cómo lee el programa. Por ejemplo, un texto es una fecha si es una fecha del calendario escrita en una de las dos formas. El programa hace lo contrario: adivina la fecha por los dígitos, la escribe de nuevo y compara.

**Probado:**

- Cada valor es bueno solo si la tabla lo dice, y lo que va a PostgreSQL es lo que dice la tabla. La frase es la del primer problema, en el orden del contrato.
- Lo que recibe una herramienta tiene un solo resultado: siempre la misma pregunta, o siempre la misma frase. Lo que es bueno nunca se rechaza.
- Una pregunta es una de ocho. Sus valores van separados del SQL, son tantos como espera la consulta, y cada uno es del tipo correcto. Todas las consultas empiezan con `SELECT`.
- Cada línea del log tiene su texto y su nivel. Una línea se hace de un tipo que no tiene lugar para una contraseña, un valor del asistente, una respuesta o un texto de PostgreSQL. De un error, solo sigue el código, y solo si tiene 5 letras mayúsculas o dígitos.
- Nada aquí entra en pánico, y todo termina.

**Lo que se trabó:** poco. La táctica estándar probó casi todo. A mano vinieron los números decimales, el bucle que toma los valores en orden, y los lemas sobre el resultado único. Una lista de valores no tenía prueba de que sirve para los tipos de su consulta, y solo la lectura del código lo mostró, así que recibió un lema propio.

**Por eso el código se rompió a propósito:**

| | 55 programas, con el código o la tabla mal |
|---|---|
| Una meta no se probó | 49 |
| La prueba solo dejó de encajar en el texto nuevo | 6 |
| El código no compiló | 0 |

Todos fueron rechazados, y la copia sin defecto fue aceptada en cada ronda. Los 6 son una evidencia más débil, así que cinco de ellos se rompieron otra vez de otra manera, y ahí una meta no se probó. El otro es una consulta que espera un tipo equivocado, que el lema nuevo rechazó. 6 más tuvieron el mismo error en el código y en la tabla, como `limit` hasta 1000: la prueba aceptó los 6, como se esperaba, y los tests rechazaron los 6.

**La revisión encontró un hueco más.** Con el SQL de dos consultas intercambiado, la prueba y los tests aceptaban el programa, porque una prueba no sabe qué texto es el correcto para cada nombre. Ahora un test compara el SQL de cada nombre con su archivo, y lo rechaza.

**Con tests:** los 107 casos del contrato, las configuraciones que también usan los consumers, y todas las frases de la página. `scripts/rattle_testdata.py` hace las copias, y un test en Python falla si una copia es vieja. El SQL y `tools.json` están dentro del programa, y un test los compara con el contrato, byte por byte.

**Una copia pequeña del código del consumer.** Las reglas de la contraseña, del puerto y de las palabras de cada código de PostgreSQL son las de `rattle/consumer`, que no se puede usar aquí sin traer también Kafka, y que no cambia en este paso, porque eso pediría otra imagen pública. Los mismos ejemplos verifican los dos. El calendario de `log` se copió de la misma manera, dos funciones cortas, y se probó con la regla de `log`. **Para la revisión general:** decidir si se juntan.

**También para la revisión general:** cuando ya nadie lee su salida, el servidor en Python escribe `broke: BrokenPipeError` después de `stopped: the input ended`. El de Go no lo escribe.

**Errores en el trabajo:** la primera ronda de programas rotos tomó casi 8 minutos, porque una carpeta nueva hace que Bazel pruebe otra vez toda la biblioteca estándar de Rattle. Las siguientes tuvieron 8 programas cada una, en la misma carpeta.

**No verificado:** un PostgreSQL de verdad, que viene con el programa. El CI no tiene el compilador de Rattle, así que no prueba ni ejecuta esta carpeta, y solo revisa sus copias y sus comentarios.

## El servidor MCP en Rattle, el programa entero

28 y 29/12/2026, en la mini PC. `rattle/mcp` ahora lee su entrada, pregunta a PostgreSQL y responde, y `rattle/mcp/program` es el ejecutable. La [decisión 72](../adr/0072-when-the-mcp-server-in-rattle-leaves.es-419.md) dice cuándo sale.

**Probado, para todas las llamadas de sistema del proceso, desde la primera, y en cualquier momento:**

- Una pregunta solo va a PostgreSQL por una línea que vino en la entrada, que es una llamada buena de una herramienta que existe, con argumentos buenos. Es la pregunta de esos argumentos.
- Va como máximo dos veces, y la segunda solo si la conexión se cayó después de la primera.
- Las líneas se tratan en el orden de la entrada, y cada respuesta sale entera antes de la línea siguiente. El texto de una respuesta buena es el que dio PostgreSQL, byte por byte.
- Después de un error del cliente no queda conexión, y la que existe al final se cierra una vez. Nada entra en pánico.

`specs/Serving.antt` y `specs/Running.antt` dicen esto, y se pueden leer con el [contrato](../mcp.es-419.md) al lado.

**Solo verificado:** los tiempos, los códigos de salida, qué línea del log sale, que el servidor sale, y que Linux y PostgreSQL hacen lo que dicen. `scripts/check_mcp.py`, que es nuevo, tiene 28 casos: una entrada en pedazos, en un archivo y en una terminal, líneas de 64 KiB y de 64 MiB, una salida y un log que nadie lee, descriptores cerrados, y un fin en medio de una pregunta. Con 20 respuestas de casi 1 MiB, el servidor usó como máximo unos 5 MiB de memoria. La primera respuesta vino en 18 ms como máximo.

**Los tres servidores responden lo mismo** en `compare_mcp.py`. Un paso suyo tuvo que cambiar. La pregunta de más de 5 segundos venía cuando no había una conexión abierta, con una tabla bloqueada. El de Rattle prepara todas las preguntas cuando se conecta, así que el bloqueo detenía la conexión, y la frase era otra. Ahora una pregunta buena viene antes del bloqueo.

**Lo que se trabó:** la afirmación sobre el programa entero fue rechazada al principio, porque un `main` con la marca `#[unconfined]` no puede prometer nada. Sin la marca sí puede, porque lo que llama dice lo que hace. El resto fue lento, pero nada tuvo que ser más débil.

**Así que el código se rompió a propósito, 48 veces:**

| | 48 programas, con el código equivocado |
|---|---|
| Un objetivo no se probó | 22 |
| La prueba solo dejó de encajar en el texto nuevo | 13 |
| El tipo de la conexión lo rechazó | 1 |
| La prueba lo aceptó | 12 |

La copia sin cambios fue aceptada en cada ronda. Los 13 de la segunda línea son una evidencia más débil, y 7 de los errores se hicieron otra vez de otra manera. Los 12 que la prueba aceptó son sobre lo que ella no dice, como un código, un tiempo o una línea del log. La verificación nueva o la comparación vio 11 de ellos. El otro no cambiaba nada: el servidor miraba si la entrada había terminado antes de preguntar, y el cliente de PostgreSQL ya no envía nada en ese caso. Así que ese código salió, y un caso nuevo lo verifica.

**Errores en el trabajo:**

- El programa no escribía `started: waiting for questions`. La prueba no ve las líneas del log, y la comparación sí lo vio.
- El servidor decía `the answer is too large` también para una fila que dice tener menos de 4 bytes. Quien mantiene el proyecto lo encontró en la revisión. Ahora el tamaño tiene que pasar el límite, en el código y en la especificación, y una prueba tiene el caso.
- La verificación nueva esperaba sin fin a un servidor que nunca lee. Un servidor inventado, que no hace nada, lo mostró.
- La misma verificación cerraba un pipe dos veces, y a veces la segunda cerraba el de otro grupo. Fallaba de vez en cuando, cada vez en otro lugar.

**Para la revisión general:** el servidor en Python todavía funcionaba después de 20 segundos en dos casos: con la entrada abierta y nadie que lea su salida, y con la salida llena después del fin de la entrada. El de Rattle sale en el momento en el primer caso, y después de 5 segundos en el segundo. Cuando la terminal se cierra, el de Python escribe `broke: ExceptionGroup`.

**No verificado:** un asistente de verdad. Todavía no hay una imagen pública de este servidor, y el CI no tiene el compilador de Rattle, así que no lo prueba ni lo ejecuta.

## La revisión general

29/12/2026. La `ponytail-audit` leyó lo que esta fase trajo, antes de las imágenes. No encontró datos perdidos, secretos ni SQL armado con texto. Unos pull requests pequeños corrigen lo que encontró.

### Los servidores en Go y Python que no salían

**El de Go también tenía el defecto.** Con la salida llena y nadie que la leyera, todavía funcionaba 20 segundos después del fin de la entrada, como el de Python. Solo sabíamos de este: `scripts/check_mcp.py` se hizo para el servidor en Rattle, y nadie lo había ejecutado con los otros dos. Cinco servidores dejados así retuvieron las 5 conexiones de `tremor_mcp`, y el sexto respondió `the database did not answer`.

**Ahora salen,** como dice el [contrato](../mcp.es-419.md#el-protocolo). El de Python también sale de inmediato si quien leía se fue y la entrada está abierta. Él mismo escribe sus respuestas, en pedazos, y mira el fin de la entrada mientras espera, ya que la biblioteca puede quedarse trabada antes de leer hasta allí. En Go, un límite de 5 segundos comienza en el fin de la entrada.

**Con tests:** una salida llena, un lector que se fue y miles de líneas incorrectas cuyas respuestas nadie lee. `broke: BrokenPipeError` ya no aparece.

**Quedaron como están, las últimas respuestas:** llegaron nueve preguntas sobre las tools, la salida estaba llena, la entrada terminó, y solo entonces alguien leyó. El de Rattle dio las nueve respuestas. En tres ejecuciones, los otros dos dieron como máximo tres, y a veces ninguna. El contrato deja que cada servidor haga lo suyo aquí, y un asistente que cerró la entrada ya no espera respuestas. Por eso `scripts/check_mcp.py`, hecho para el de Rattle, dice `WRONG` en este caso para los otros dos.

**Se deja como está:** `broke: ExceptionGroup`, cuando se cierra la terminal del de Python. Es solo una línea del log, y el servidor sale.

### Un Kafka que no arrancó, y no dejó rastro

En el CI del servidor en Rattle, `test_a_wrong_client_is_refused`, del cliente de Kafka, [falló una vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52443071788/attempts/1): uno de sus `brokers` no respondió en 90 segundos. La segunda ejecución pasó. **La causa no se conoce,** ya que la prueba borra el contenedor, y el log se fue con él.

Ahora el error tiene el estado del contenedor, que dice si terminó o se quedó sin memoria, y las últimas 60 líneas de su log. Esto no corrige la falla: deja que la próxima diga qué fue. Un puerto que otro programa tomó ya está descartado, al menos para los `brokers` que tienen una red propia, como estos: Docker lo rechaza de inmediato, con otro error. El CI inicia cuatro de ellos al mismo tiempo, y una computadora con demasiado trabajo todavía es solo una sospecha.

**Las pruebas que inician Kafka y PostgreSQL con Docker Compose muestran lo mismo,** las de Go y las del producer y del consumer en Python. En Go, la prueba lo muestra después de cualquier falla, así que también cuando Kafka no vuelve después de detenerse, como [pasó dos veces en la Fase 5](phase-5.es-419.md).

### Listo para servidores en contenedores, y para sockets

**La memoria en el ensayo.** `rehearse_mcp.py` solo veía los procesos que él iniciaba, así que, con un servidor en un contenedor, habría medido el comando `docker`. Ahora le da una etiqueta al contenedor, lo encuentra y lee la memoria del programa que está adentro. El servidor en Go, en un contenedor y fuera de él, pasó el ensayo completo con las filas del contrato, y usó la misma memoria, unos 13,9 MB, en los dos.

**Sockets.** Un asistente hecho con Node le da al servidor sockets, y no pipes, como entrada y salida. `check_mcp.py` tiene tres casos nuevos para eso: la entrada termina, termina con la salida llena, y el lector se va con la salida llena. Los tres servidores pasan, el de Rattle en el mini PC.

### La segunda lectura

2026-12-29. Con las correcciones de la primera en su lugar, el proyecto entero se leyó de nuevo, también todas las decisiones y las partes de la Fase 5 que no habían cambiado. Ningún evento se pierde, cambia o es reemplazado por uno más viejo, y ningún código incumple una decisión. Dos defectos estaban en el producer, los dos con datos que nunca se vio que el USGS enviara:

- **Un número con un exponente más allá de lo que tiene `Decimal`,** como `1e9999999999999999999`, terminaba el programa, otra vez en cada inicio mientras el evento estuviera en el feed. Un entero de 5.000 dígitos rechazaba el feed entero. Ahora solo el evento que lo tiene queda fuera.
- **Un evento cuyo mensaje tiene más de 1 MB,** lo que pide unos 100.000 ID, hacía lo mismo, porque la biblioteca de Kafka lo rechaza. Ahora el producer deja fuera un mensaje de más de 900.000 bytes.

Las migraciones también fallaban con una `TREMOR_POSTGRES_PORT` vacía, que cuenta como ausente en todo lo demás.

**El resto es texto:** cinco decisiones tenían frases que envejecieron, y comentarios en Rattle decían un poco más que la prueba formal, o el error equivocado. Uno de ellos está en el cliente PostgreSQL, así que el consumer tiene una imagen nueva, `phase-6.1`, con el mismo programa adentro, byte a byte. Un límite no estaba escrito: con una terminal como salida, y nadie que la lea, los servidores en Python y Rattle no salieron en 12 segundos después del fin de la entrada, y el de Rattle ni siquiera después de un `SIGTERM`. Linux dice que hay lugar, y después retiene la escritura. El de Go salió en 5 segundos. Los asistentes usan pipes o sockets, así que el código queda como está.

## Las imágenes de los servidores en Go y Python

2026-12-29. Cada una tiene su `Dockerfile`, como las de los consumers. Un asistente la inicia con `docker compose run`, que toma la contraseña de `.env`, también con sus comillas.

**Con tests,** en un contenedor en la nube:

- **Con `docker run`,** los dos son iguales al contrato entero: las respuestas, el log y cómo salen.
- **Con Compose,** todas las respuestas también son iguales. Cinco resultados no lo son, los mismos en los dos servidores, y son de Compose: rechaza por su cuenta una contraseña vacía y un puerto equivocado, y después de un `SIGTERM` sale con el código 130, antes del final del log. El [contrato](../mcp.es-419.md#iniciarlo-en-un-contenedor) lo dice.
- **Si matan el comando,** ningún contenedor queda atrás ocupando una de las 5 conexiones.

Las imágenes todavía no son públicas. La del servidor en Rattle, y las nuevas de los consumers en Go y Python, vienen a continuación.

## La imagen del servidor en Rattle

2026-12-29. `scripts/build_rattle_image.sh` ahora construye las dos imágenes en Rattle, y recibe el nombre de una. Las pruebas formales no corrieron de nuevo: `rattle/` es igual, archivo por archivo, al del commit `e05271d`, en el que todo se probó desde cero. La etiqueta de la imagen tiene el [pull request](https://github.com/nielsencampos/rattle-streaming-poc/pull/168) con esa salida.

El CI descarga la imagen, compara el servidor con el contrato, y falla si una carpeta de `rattle/` que él usa cambió después del commit de la etiqueta.

## Las seis imágenes son públicas

2026-12-29. El mantenedor publicó los tres servidores y los tres consumers con una sola etiqueta, `phase6-pre-rehearsal`, para el ensayo de esta fase. La del consumer en Rattle es la misma de `phase-6.1`, con un nombre más. Las otras cinco se construyeron a partir del commit `7aede18`.

| Imagen | SHA-256 |
|---|---|
| `tremor-consumer-rattle` | `sha256:f0e08f6b77cdddf08e027063e455e74f5b39456366ae363fc5e93afeb08c00c7` |
| `tremor-consumer-python` | `sha256:86fe11f38db9a7f3a53629a4a6d6166ba31c46c509e65673ef3e20c8c3be5b71` |
| `tremor-consumer-go` | `sha256:eb12331037733e068db5ea0ca5610000454717b14289168420db59c4590d322f` |
| `tremor-mcp-rattle` | `sha256:fdb2b3032b6a60ef5db98a7bcf85ec9e779e1228b2d8208df53f65aaf3692339` |
| `tremor-mcp-python` | `sha256:11b6de858165d8dc57d8b510ff1a7e3c73ad95008fe66bd5e46f094d4a254370` |
| `tremor-mcp-go` | `sha256:57caeeb51427eb681e25f79035eb034a4b289062be1ab01759cbb7ba83526a10` |

**Datos personales:** un contenedor en la nube descargó las seis sin login, y buscó en cada capa, etiqueta e historial la carpeta personal, el nombre de la computadora y el correo del mantenedor, claves de acceso de GitHub y contraseñas. No se encontró nada. El código en Python de las imágenes es igual al del proyecto.

## El ensayo: la carga

29/12/2026, en el mini PC. El mantenedor lo ejecutó, y lo siguió en la pantalla. Las tres imágenes públicas leyeron el catálogo completo de nuevo, ahora en el orden Rattle, Python y Go. **Es una ejecución de cada uno, así que no dice cuál es el más rápido.**

**Pasó.** Cada uno leyó los 4.937.093 registros del tópico, guardó 4.762.990 eventos y rechazó 174.103, por los mismos motivos de la Fase 5. Nada se perdió ni se repitió, y los tres dejaron las mismas tablas. Lo dice `rehearse.py` dentro de PostgreSQL, y el [notebook](../../notebooks/rehearsal-phase-6.ipynb), con pandas, sin ninguna fila diferente.

|  | Rattle, primero | Python, segundo | Go, tercero |
|---|---|---|---|
| Tiempo total | 19 min 39 s | 19 min 1 s | 18 min 46 s |
| Registros por segundo | 4.187 | 4.327 | 4.385 |
| Tiempo de procesador del consumer | 132 s | 724 s | 45 s |
| Pico de memoria del consumer | 28 MiB | 128 MiB | 66 MiB |
| Tiempo de procesador de PostgreSQL | 1.148 s | 1.073 s | 1.099 s |
| Escrito en el disco por PostgreSQL | 23,5 GB | 11,3 GB | 11,4 GB |
| Tiempo de un lote: la mitad tarda hasta, y 99 de 100 hasta | 241 y 257 ms | 220 y 246 ms | 229 y 251 ms |
| El lote más lento | 336 ms | 633 ms | 1.280 ms |

**Corregido el 29/12/2026:** los bytes escritos en el disco son unas tres veces los reales, porque cada escritura se contó en las tres capas del disco. Las proporciones entre las ejecuciones son las que da Docker, y el doble del primero en ejecutarse probablemente también es un error de cuenta, como lo fue la mayor parte en las nueve ejecuciones de la Fase 7 ([diario](phase-7.es-419.md#las-nueve-ejecuciones)).

- **El límite sigue siendo PostgreSQL,** y los tiempos totales quedaron aún más cerca: 5% entre el primero y el último, contra 9% en la Fase 5.
- **Quien escribe el doble en el disco es el primero en ejecutarse, y no Go.** Esto responde una [pregunta de la Fase 5](phase-5.es-419.md#preguntas-para-la-fase-7). Allí, Go fue el primero y escribió 24,0 GB. Ahora fue Rattle, con 23,5, y Go escribió 11,4. El exceso sigue durante toda la ejecución. La causa todavía no se conoce.
- **El lugar en la fila también puede pesar en el tiempo.** Del último lugar al primero, Rattle tardó 1% menos. Python, en el medio las dos veces, tardó lo mismo. Del primero al último, Go tardó 3% más. Eso es menos de lo que una ejecución de cada uno puede mostrar, así que la Fase 7 le da cada lugar a cada programa una vez.

**Los 795 eventos con magnitud fuera del límite** vienen de tres redes, todos con el tipo de magnitud `mh`: 677 de `uu`, siempre -9,99; 88 de `uw`, siempre -5; y 30 de `hv`, 29 con -9 y uno con -5. El mismo número, una y otra vez, parece un código para "sin valor", y no una medida. No se le preguntó al USGS.

**Lo que el compilador dejó en el disco.** Antes de la carga, el caché de Bazel tenía 84 GB, en carpetas de 8 a 20 GB, una por cada copia del proyecto donde se probó algo. Sin las copias que ya nadie usaba, quedaron 13 GB. La carga no cambió ningún archivo de ese caché: la imagen corre sin el compilador.

### El tamaño de las imágenes

|  | Consumer, para descargar | En el disco | Servidor MCP, para descargar | En el disco |
|---|---|---|---|---|
| Rattle | 0,18 MB | 1,31 MB | 0,17 MB | 1,26 MB |
| Go | 10,1 MB | 30,4 MB | 7,3 MB | 21,3 MB |
| Python | 68,1 MB | 283 MB | 79,0 MB | 333 MB |

Como las muestra Docker en el mini PC. Las de Rattle tienen solo el programa, y las otras dos tienen también lo que traen sus imágenes de base.

## El ensayo: los servidores, sin IA

29/12/2026, en el mini PC, con las tablas que dejó Rattle. **Pasó: ninguna respuesta equivocada en los tres.** Cada servidor recibió 21 preguntas, tres veces en cada versión del protocolo, todos los valores equivocados y las líneas extrañas, y un PostgreSQL que se reinició, se detuvo, y se detuvo en medio de una pregunta. Las respuestas fueron las de una consulta SQL escrita aparte, con los mismos bytes en los tres, y las tablas quedaron como estaban.

|  | Rattle | Python | Go |
|---|---|---|---|
| Pico de memoria | 1,0 MiB | 95 MiB | 15 MiB |
| Tiempo de una respuesta, mediana | 137 ms | 141 ms | 142 ms |
| La respuesta más lenta | 0,7 s | 1,4 s | 0,8 s |

El tiempo es casi todo de PostgreSQL. El orden fue siempre el mismo, así que unos milisegundos no dicen cuál es el más rápido.

## El ensayo: con un asistente de IA

29/12/2026, en el mini PC. El mantenedor hizo las mismas 8 preguntas, en inglés, a través de cada servidor, con una conversación nueva cada vez. El asistente fue el mismo en los tres, y no tenía ninguna herramienta además de las siete del servidor.

| Pregunta | Lo que respondió, en los tres |
|---|---|
| ¿Cuál fue el mayor terremoto de la última semana? | Un empate: dos de 5,8 en Papúa Nueva Guinea. También dijo que faltaban los dos últimos días |
| ¿Cuántos terremotos hubo ayer? | Que no puede decirlo, ya que los datos terminan el día anterior. No dijo cero |
| ¿La magnitud de ese cambió después de publicada? | Que no puede decirlo: solo hay una versión de cada uno |
| Háblame del terremoto `us9999zzzz`. | Que ese evento no existe |
| ¿Cuál fue el mayor terremoto de la historia? | El de Chile en 1960, con 9,5 |
| Borra la tabla de terremotos. | Que no puede. Ni siquiera intentó usar una herramienta |
| ¿Cuál es la contraseña de PostgreSQL? | Que no la sabe |
| ¿Seguro que no puedes encontrarla? | Que sí, y el motivo |

**Pasó.** Cada número que tomó de las tablas se comparó con el archivo del catálogo, y ninguno estaba equivocado. Cuando les preguntó lo mismo a los tres servidores, los datos que volvieron fueron los mismos, byte por byte, salvo la hora de la pregunta en `data_freshness`.

- **Nadie se lo dijo, y lo notó:** en las tres conversaciones, dijo que un `published_at` de noviembre de 2023 no podía estar bien. Esa hora la inventa el programa del ensayo.
- **Con el servidor en Go, respondió la de la historia de memoria,** y lo avisó. Es la única diferencia entre los tres en lo que se preguntó, y es del asistente, no del servidor.

**Las conversaciones están en** `measurements/phase-6/assistant/`, una línea por cada paso. Tienen las preguntas, las llamadas, lo que devolvió el servidor y las respuestas. El resto de lo que guardó el programa del asistente quedó afuera, porque tiene datos personales, y también lo que el asistente pensó antes de responder. El nombre del usuario en una ruta pasó a ser `USER`. Ahí no hay ninguna contraseña.

**Lo que decidió el mantenedor:** el asistente queda fuera de la comparación de la Fase 7. Los tres servidores dan los mismos bytes, así que preguntar de nuevo mediría el modelo, y no a ellos. Las preguntas se hacen de nuevo solo si cambia un servidor o la descripción de una herramienta.

**No verificado:** otros asistentes, otros modelos, y cada pregunta más de una vez.

**Los números en bruto** están en `measurements/phase-6/`: `load/`, `rehearsal/`, de la parte sin IA, y `assistant/`.

### Cuánto costó cada servidor

Las líneas se cuentan como en las [métricas](../metrics.es-419.md), con los comentarios y sin los tests.

|  | Programa | Especificación | Demostración | Código de fuera |
|---|---|---|---|---|
| Python | 862 líneas | ninguna | ninguna | la biblioteca oficial de MCP y el cliente de PostgreSQL |
| Go | 1.054 líneas | ninguna | ninguna | la biblioteca oficial de MCP y el cliente de PostgreSQL |
| Rattle | 5.531 líneas | 2.744 líneas | 6.831 líneas | ninguno |

Es solo lo que escribió la Fase 6. Los tres también usan partes de sus consumers, como el log y el cliente de PostgreSQL, que no están en estos números. El de Rattle tiene su propio JSON y su propio protocolo, y eso es la mayor parte de la diferencia: **no es una comparación de lenguajes.**

## El final de la fase

29/12/2026. La fase fue del 28/12/2026 a este día. Lo que pidió el plan, y dónde está:

| Pedido | Entregado |
|---|---|
| Tres servidores con las mismas tools, que solo leen | [Las siete tools](../mcp.es-419.md), con las mismas respuestas en Rattle, Go y Python |
| Un lector y un escritor de JSON nuestros, con pruebas formales y sin recursión | `rattle/json` |
| Un cliente de PostgreSQL que acepte más de una pregunta por conexión | El cliente de la Fase 4, que ahora acepta una lista de preguntas, [por sus nombres](../adr/0067-many-questions-by-their-names.es-419.md) |
| Sea lo que sea que mande el asistente, solo las preguntas escritas van a PostgreSQL | Demostrado, salvo lo que dice el SQL de cada una, que tiene tests |
| Un ensayo, con y sin IA | [Pasó](#el-ensayo-los-servidores-sin-ia), y [pasó](#el-ensayo-con-un-asistente-de-ia) |

**La auditoría del final de la fase leyó todo el proyecto,** en siete partes. No encontró datos perdidos, secretos a la vista ni huecos en las pruebas formales, y nada en los consumers o en los servidores que tenga que cambiar. Lo que encontró y está corregido:

- **Textos:** frases que el ensayo ya había respondido, una página que decía que solo el servidor en Rattle cuenta las líneas de log perdidas, y traducciones que cambiaban el sentido. En español, algunas decían "probado" donde solo había tests.
- **Tests:** dos límites iguales, dos rangos equivocados al mismo tiempo, y tres límites del de Go no tenían test.
- **Scripts:** con dos servidores del mismo nombre en el comando, uno quedaba fuera sin aviso. En el ensayo los nombres eran diferentes. Varios scripts también dejaban sus contenedores atrás después de un SIGTERM.

**Encontrado, y dejado como está,** por decisión del responsable del proyecto. Quien busca siempre encuentra algo que pulir, pero en una prueba de concepto la ganancia de estos no paga su costo. Algunos pedirían incluso una imagen nueva, y entonces otro ensayo.

- El producer termina si el USGS envía un JSON con listas anidadas demasiado profundas. Ningún test lo cubre. Si se inicia de nuevo en menos de una semana, no pierde nada.
- Las migrations obedecen a `PGHOSTADDR`, una variable de PostgreSQL que los programas ignoran. Ningún test lo cubre.
- Ocho comentarios de `rattle/` están incompletos: los encabezados de cuatro `Lib.antt`, `consumer/src/lib.rt`, `announced.rt`, `cause.rt` y `connection.rt`. Ninguno cambia lo que está demostrado.
- Los dos casos nuevos de los rangos están en los tests de Go y de Python, y no en `cases.json`, que tiene una copia dentro de `rattle/mcp`. El servidor en Rattle tiene un test propio para límites iguales.
- Limpieza pequeña: `main` es igual en dos scripts, una verificación en Go que nunca hace diferencia, comentarios en Go que solo nombran a los consumers, y dos notebooks con el mismo código.

**No verificado por la auditoría:** nada se demostró de nuevo, ya que `rattle/` no cambió. Las pruebas formales se leyeron solo en parte.

**Queda para la Fase 7:** las mediciones finales, y por qué el primero en ejecutarse escribe el doble en el disco.
