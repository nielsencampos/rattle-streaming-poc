# Diario de la Fase 3: el cliente de Kafka

[English](phase-3.md) · [Português (Brasil)](phase-3.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en la mini PC del mantenedor, así que los tiempos son de esa máquina. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

24/12/2026. Cuatro preguntas, antes de cualquier código del cliente. Nada cambió en el proyecto.

**1. ¿Una sola espera puede ver el socket y el SIGTERM juntos?** Sí. Un programa se suscribe con `std::signal::Signals`, conecta sin bloquear (`EINPROGRESS`, después `poll`, después `SO_ERROR`) y espera hasta 5 segundos por los dos en un solo `poll`. Un servidor en Python hizo el otro lado:

| Qué pasó durante la espera | Qué vio el programa | Tiempo hasta salir |
|---|---|---|
| SIGTERM, 20 veces | la señal, todas las veces | 0,81 ms como máximo |
| Bytes | bytes | 0,32 ms |
| El servidor cerró | el fin de la conexión | 0,46 ms |
| Los dos juntos | la señal, que mira primero | 0,53 ms |
| Nada | nada | los 5 segundos |

Está probado formalmente que el programa nunca entra en pánico. Los tiempos solo se midieron. El tactic por omisión dejó dos objetivos, que cada entrada de `poll` empieza sin respuesta, cerrados con `next_entry` y `no_entries`. La lectura del código de `Signals` mostró una regla: falla si el programa ya intentó crear un hilo.

**2. ¿Cómo recibe una biblioteca una función con contrato, y qué se puede probar de un loop que nunca termina?** Con un trait que tiene un miembro fantasma, un valor que solo existe en la prueba formal. El loop tiene un invariante, y en cada llamada la biblioteca tiene que probar lo que el método exige. El primer prototipo tenía un método que guarda, una fuente de `records` de la que no se sabe nada y un loop sin fin. Se probó con un lema corto. Cinco errores puestos a propósito, todos rechazados.

**3. ¿Qué errores pasan solos?** El código de Kafka 4.4.0 tiene la respuesta en dos lugares, que no coinciden: la clase de cada error, en `Errors.java`, y lo que hace el consumidor, en `FetchCollector.handleInitializeErrors`. Según la clase, el error 2, un mensaje corrupto, se puede pedir de nuevo, y el consumidor se detiene en él. La [decisión 21](../adr/0021-how-long-to-wait-and-when-to-stop.es-419.md) tiene la lista.

**4. ¿Y si la dirección anunciada no es 127.0.0.1?** Ya no lo es: nuestro Compose anuncia `localhost`. [Decisión 22](../adr/0022-where-the-client-connects-and-starts.es-419.md).

### Lo que hizo un Kafka real

El Kafka 4.4.0 de nuestro Compose, en un proyecto propio, borrado después. Los límites de Fetch, con 15 `records` de 100 kB y 3 segundos de espera máxima:

| Pedido | Tiempo | Qué vino |
|---|---|---|
| `min_bytes` 1 MiB, `partition_max_bytes` 1 MiB | 14 ms | 1.048.576 bytes de `records` |
| `min_bytes` 1 MiB y 1 byte, `partition_max_bytes` 1 MiB | 3.007 ms | lo mismo |
| `min_bytes` 1 MiB, `partition_max_bytes` 2 MiB | 4 ms | 1.501.080 bytes |
| `min_bytes` 2 MiB, `max_bytes` 1 MiB, `partition_max_bytes` 4 MiB | 2 ms | 1.048.576 bytes |
| 200 kB, con 100 kB que llegan a los 0,5 s y 150 kB a 1 s | 1.006 ms | los dos |
| Un batch de 2,5 MB, con límites de 1.000 bytes | 4 ms | el batch entero |
| Un offset muy por encima del final | 4 ms | error 1 |

La segunda línea es la trampa que el mantenedor sospechaba: los datos estaban ahí, y Kafka esperó todo el tiempo. La cuarta muestra que Kafka baja el `min_bytes` hasta el `max_bytes`, pero no hasta el límite de la partición.

Después Kafka dejó de estar mientras cinco loops le preguntaban, cada uno cada 20 ms: Metadata, el primer y el último offset, y Fetch desde un offset descartado y desde el final.

| | `docker restart` | `docker kill`, después `docker start` |
|---|---|---|
| Antes de cerrar | error 6 en Fetch y ListOffsets, 5 en Metadata | nada |
| Hasta responder de nuevo | 3,2 s | 12,5 s |
| Mientras tanto | conexiones rechazadas, y muchas aceptadas y cortadas | conexiones rechazadas; el filtro de la salida escondió las cortadas |
| Un offset bueno respondido con error 1 | nunca | nunca |

**Una corrida que no dijo nada.** La primera corrida con `docker kill` observó durante 12 segundos después del inicio, y Kafka todavía no había vuelto. Corrió de nuevo con 28 segundos.

Cada caso corrió una vez, así que "nunca" es lo que se vio, no una regla. El puerto acepta y corta conexiones por Docker, que lo abre antes que Kafka. Así que una conexión no es señal de que Kafka volvió, y la espera solo vuelve al comienzo después de una respuesta buena.

## Pull request 1: las decisiones

24/12/2026. El mantenedor aprobó el reconocimiento y las seis decisiones, con cinco cambios, y pidió la respuesta solo con batches de control en el prototipo.

**El prototipo encontró un hueco en su propia especificación.** El primer contrato decía que lo guardado es exactamente donde empiezan los próximos `records`. Una respuesta solo con batches de control rompe eso, porque el offset avanza y no se guarda nada. Así que "igual" pasó a ser "no después". Se probó en la primera corrida, y 5 de 6 errores puestos a propósito se rechazaron. El sexto pasó: después de un `TryAgain`, el loop saltaba al próximo offset, y los `records` que faltaban desaparecían en silencio. "No después" acepta cualquier salto, no solo por encima de batches de control.

La corrección tiene dos partes:

- La fuente de los `records` dice qué `offsets` tienen un record para la aplicación, y promete que cada respuesta los trae todos. Esa es la suposición sobre Kafka, ahora escrita.
- El invariante del loop dice que no hay ninguno de esos `records` entre lo guardado y el offset actual. La función que elige los `records` tiene que dar exactamente los del rango, y no solo algunos.

Este es el invariante del loop, con la definición que usa:

```antt
turns = λ now. (g.H-Handler.position now.handler.old ≡ now.saved) × (now.saved ≤ now.offset)
  × Covers g.S-Source.is_record now.saved now.offset [];

Covers is_record low high xs = (x : ℕ) → low ≤ x → x < high → is_record x ≡ true → Has x xs
```

Con dos lemas sobre la elección de los `records`, todo se probó. `bazel build` llevó 4 min 10 s para el prototipo antes de esta corrección, casi todo en la biblioteca de Rattle, con el caché vacío, y 3,5 s para el corregido.

**Roto a propósito**, uno por vez, los 9 rechazados por la verificación rápida, `.dev`: el salto después de un `TryAgain`; `saved_to` antes del comienzo; `saved_to` después del próximo offset; el SIGTERM en la espera que da el próximo offset como guardado; un batch de control contado como guardado; una respuesta con un record tratada como control; `records` viejos entregados; el primer record perdido; y una función que dice que guardó menos que su posición.

**Al correr:** la función pidió otro intento en el offset 3, pasó por un batch de control en 5 y 6, y se detuvo en el 8. Imprimió 0, 1, 2, 3, 4 y 7, una vez cada uno. Con la señal en la espera, salió en el 3 sin un nuevo intento. La fuente y la señal se inventaron dentro del programa: aquí no hubo red ni SIGTERM de verdad.

**Qué cambia en los próximos pull requests.** Un contrato que solo dice "dentro del rango" también acepta perder `records`. Las reglas del pull request 2 tienen que decir qué `records` salen, y no solo dónde pueden estar.

**La revisión.** `/ponytail-review` encontró dos errores en las decisiones, los dos corregidos. La regla sobre el líder en la decisión 22 detendría al cliente en cada reinicio de Kafka, porque en ese momento Metadata da el error 5 y el líder -1: ahora los códigos de error van primero. Y la decisión 17 no decía qué pasa cuando el SIGTERM llega durante la función y la respuesta es `TryAgain`: el cliente sale.

**Una regla que estaba equivocada.** El mantenedor aprobó el pull request y pidió una regla más en la decisión 21: una respuesta que llega entera, pero equivocada, detiene al cliente. Uno de los casos era una partición que se pidió y falta. Antes de escribirla, cada caso se buscó en el código de Kafka 4.4.0, en busca de un motivo para intentar de nuevo. Para los otros no se encontró ninguno. Pero el consumidor no falla cuando falta una partición: `FetchSessionHandler` tiene un camino para una respuesta sin ningún tópico, con el comentario de que eso no es un error. En el broker, `KafkaApis` manda exactamente eso, a propósito, a un cliente que se pasó de una cuota.

Así que la primera regla detendría a un cliente sano el día en que alguien configurara una cuota. Nuestro Compose no tiene ninguna, así que ningún test con él lo mostraría. La regla ahora tiene esa única excepción. Todo esto sale de leer el código: el pull request 6 lo prueba con una cuota de verdad, y tiene que mostrar la espera, que ningún `record` se pierde ni se repite, y que el cliente avanza aunque la cuota siempre se exceda.

## Pull request 2: las reglas, sin IO

24/12/2026. El módulo `client` empieza, solo con sus reglas: qué `records` de una respuesta llegan a la aplicación, qué dice una respuesta de Fetch, los códigos de error, las esperas y la configuración. La [decisión 23](../adr/0023-what-the-client-checks-and-hands-over.es-419.md) tiene lo nuevo.

**La especificación vino primero.** El mantenedor la aprobó antes de que existiera ninguna función. Tenía las definiciones y pequeños ejemplos, que el verificador calcula. Uno parte de los bytes de un Kafka real, pidiendo desde el offset 2, y da los `records` 2 a 7. Sus horas se leyeron a mano en los bytes. Con una de ellas equivocada en 1 ms, el build la rechazó.

**Lo que cambió la aprobación.** Los `offsets` que no caben en 64 bits tienen ahora errores propios, para un record y para el próximo offset. Los errores ahora dicen `offsets`, y no diferencias. Y dos casos tienen un ejemplo: un record repetido antes del offset pedido, y un defecto dentro de un batch de control.

**Un motivo concreto para detenerse en un record repetido.** La sesión del mantenedor encontró que el broker no verifica el `offset_delta` de un batch sin compresión. Se verificó otra vez en `LogValidator`: el loop cuenta los `records` y nunca lee sus diferencias. Ningún Kafka real lo mostró todavía: el pull request 6 lo intenta.

**Las pruebas formales fueron cortas.** Los invariantes de los dos loops dicen que el defecto de lo que falta es el defecto de todo, y que lo ya entregado más lo que falta es todo. Con eso, el tactic por omisión hizo casi todo: 5 respuestas a mano. La que trata de una vuelta del loop sobre los `records` tiene 52 líneas, y las otras tienen de 6 a 18. Los códigos de error, las esperas y la configuración no necesitaron ninguna. Usar `record` como nombre de variable costó dos intentos, porque es una palabra del lenguaje.

Tres hechos sobre la propia regla están probados aparte, sin código: los `records` salen en orden y dentro del rango, no falta ninguno de los pedidos, y el próximo offset avanza si vino algún batch.

**Roto a propósito**, 35 errores, cada uno solo en una copia del módulo, juzgados por `bazel build`, todos rechazados. Los primeros 33 llevaron 1 min 13 s con 8 procesos, junto con una copia sin romper, que pasó. Pero 7 de los rechazos decían poco: el error había cambiado el nombre de un hecho que la prueba cita, y un nombre que falta se rechaza sea cual sea el código. Esos se pusieron de nuevo, manteniendo la forma del código o adaptando la prueba al nombre nuevo, y se rechazaron por el motivo correcto. Los 35 son:

- **`records`:** uno repetido aceptado, o saltado en silencio como hace Kafka; uno fuera de su batch aceptado; el primero o el último perdido; uno solo entregado; los anteriores al offset entregados; encabezados perdidos; clave y valor intercambiados.
- **Hora:** la primera del batch en lugar de la mayor; la diferencia ignorada; los dos tipos intercambiados; una negativa tratada como ninguna; -1 entregado; una suma que da la vuelta; una que no cabe reemplazada por el número mayor.
- **Batches:** uno de control entregado, o que no mueve el offset; el próximo offset sacado del último record, o uno menos; aceptar batches fuera de orden; uno que termina antes de su comienzo aceptado; ningún avance aceptado; solo un batch cortado aceptado.
- **Respuesta:** una partición que falta tratada como cuota, y al revés; el `correlation_id`, el tópico o la partición sin verificar; dos tópicos aceptados, o dos particiones; el código de error -1 ignorado.
- **Reglas pequeñas:** un mensaje corrupto pedido de nuevo; una espera de cuota sin límite; un límite de respuesta sin margen.

**Tests:** 7, que corren. Uno tiene un millón de `records` en un batch y otro cien mil batches, porque la prueba formal no ve la pila.

**La revisión.** El pull request se abrió sin `/ponytail-review`, que las reglas piden antes. La sesión del mantenedor lo revisó, no encontró errores en las reglas, y pidió esa revisión. Esta no encontró nada malo en el código ni en las reglas, y encontró cuatro errores en el texto, todos corregidos:

- Este diario decía que las 5 respuestas a mano tenían pocas líneas cada una. Una tiene 52.
- También decía que la aprobación agregó el ejemplo de una respuesta en la que no vino nada. Ese ya existía.
- 30 definiciones y pruebas no tenían un comentario propio, que las reglas del proyecto piden.
- 21 nombres importados no se usaban.

Ninguna función, contrato o regla cambió. La sesión del mantenedor también encontró un comentario cortado en medio de una frase, ahora corregido.

## Pull request 3: un mensaje entero, de ida y de vuelta

24/12/2026. El cliente manda un pedido y recibe la respuesta, o dice por qué no. La [decisión 24](../adr/0024-how-the-bytes-of-a-message-move.es-419.md) tiene las reglas: las vueltas, el límite de tiempo, qué quiere decir cada respuesta de `poll`, y qué errores de Linux son una conexión perdida.

**La especificación vino primero**, y la aprobación cambió cuatro puntos: la espera redondeada hacia arriba, las respuestas que `poll` da sin que nadie las pida, una espera demasiado larga para `poll`, y la lista de los errores. Un quinto cambio, un tipo para la conexión que se cierra sola cuando hay un error, va al pull request 4, con `connect`.

**Las pruebas formales tardaron 15 minutos**, desde el commit de la especificación hasta un build que pasó. El contrato sigue las llamadas: cada una solo puede venir donde la especificación lo dice. El invariante del envío tiene una línea que importa: lo que ya salió, seguido de lo que falta, es el mensaje. El tactic por omisión hizo las funciones puras, y 33 objetivos sobre las llamadas necesitaron una respuesta a mano. Tres hechos sobre las reglas están probados sin código:

- En cualquier momento, también después de un error, lo que Linux llevó es el comienzo del mensaje: nada repetido, nada salteado.
- Una espera tiene al menos 1 ms, queda por debajo de 2 ^ 31 y nunca pasa del límite.
- Después de una respuesta de `poll` que trae algo, el paso siguiente nunca es otra espera.

**Cada pregunta, y qué la responde.** Los tests son los 34 casos de `scripts/check_client.py`, un servidor falso en la misma máquina:

| Pregunta | Con prueba formal | Solo con tests | Suposición sobre Linux |
|---|---|---|---|
| Envíos y lecturas parciales | cada byte una vez, en orden, y tantos como se pidieron | una respuesta byte a byte, en pedazos impares y de 5 MiB; un pedido de 20 MiB leído despacio | que llevó o escribió los bytes que dice |
| SIGPIPE | todo envío tiene `MSG_NOSIGNAL`, y el error 32 es una conexión perdida | `strace` no ve ningún SIGPIPE | que esa opción impide la señal |
| Un solo límite de tiempo | calculado una vez, nunca renovado, y ninguna espera empieza después de él | un byte cada 20 ms, un servidor que nunca lee y uno que nunca responde: todos terminan en 1 s | que `poll` despierta a tiempo |
| El reloj | siempre es `CLOCK_MONOTONIC` | nada: la hora de esta máquina no se cambió | que nunca vuelve atrás |
| El tamaño | solo de 4 hasta el límite sigue adelante, y nada se pide después de uno rechazado | -1, 0, 3, 4, el límite, uno más, el menor número de 32 bits; conexión cerrada después de 0, 2 y 4 bytes y en el medio | nada |
| SIGTERM | con una señal en la respuesta de `poll`, ningún otro byte se mueve | sale en menos de 5 ms, en un envío, en una lectura y con bytes que llegan sin parar; la señal sigue ahí después | que `poll` muestra la señal |

Otras dos cosas solo tienen tests. La memoria crece con lo que llega, y no con el tamaño que el servidor anuncia: con 2 GiB anunciados y 512 MiB permitidos, el programa vive. Y el programa termina: una prueba formal de eso necesita un reloj que avanza.

**Vueltas en vano.** La sesión del mantenedor había visto 1.033 vueltas en el último milisegundo de una espera redondeada hacia abajo. Con el redondeo hacia arriba, un servidor en silencio cuesta tres llamadas a `poll`, `sendto` y `recvfrom` en total, con límites de 1 ms a 1 s. Las llamadas al reloj no entran en el kernel, así que `strace` no las cuenta.

**Roto a propósito**, 36 errores, cada uno solo en una copia del módulo, juzgados por `bazel build`, todos rechazados. Una copia sin romper pasó. Cinco de los rechazos venían solo de un nombre que había cambiado, así que esos errores se plantaron de nuevo con la misma forma del código, y se rechazaron por el motivo correcto. Los 36 son:

- **Llamadas:** sin `MSG_NOSIGNAL`; sin `MSG_DONTWAIT`, en el envío o en la lectura; el reloj que se puede ajustar; una llamada de más al reloj.
- **Tiempo:** la espera redondeada hacia abajo; una espera por encima de 2 ^ 31; el propio límite no tomado como el final; el límite renovado después del tamaño; un límite más tarde para el tamaño; una lectura sin límite; segundos que dan la vuelta.
- **`poll`:** bytes que esconden una señal; una señal ignorada; `POLLNVAL` ignorado; una respuesta vacía que sigue adelante; `POLLERR` solo que espera de nuevo; todo movimiento tomado como seguro.
- **Errores:** `EAGAIN` que siempre espera de nuevo, o nunca; `EINTR` que lo termina; `EBADF` como conexión perdida; `EPIPE` como defecto.
- **Bytes:** los mismos enviados de nuevo; un envío parcial, o una lectura parcial, tomado como entero; más bytes pedidos de los que faltan; el último byte de cada parte perdido; el final de la conexión tomado como el final de la respuesta; un byte menos que lo anunciado.
- **Tamaño:** los de 0 a 3 aceptados; uno negativo leído como un número grande; el propio límite rechazado; un byte por encima de él aceptado; el límite ignorado; los cuatro bytes leídos al revés.

**Rompiendo también los tests.** Cuatro errores se plantaron en la especificación y en el código a la vez, o donde la prueba formal no dice nada, para que solo el test pudiera verlos. Eso mostró que dos de los tests no valían nada:

- **SIGPIPE.** Sin `MSG_NOSIGNAL`, todos los casos seguían pasando. Los primeros daban el error 104, que viene sin señal. Con un caso para el error 32, pasaron otra vez: todo programa en Rattle empieza ignorando SIGPIPE, como en Rust. Así que esa opción es una segunda traba. Ahora el test falla si `strace` ve la señal.
- **El redondeo.** Con la espera redondeada hacia abajo, un silencio de 1 s pasaba, porque Linux termina tarde una espera larga, y eso esconde el último milisegundo. Ahora el test tiene límites de 1 a 5 ms, y falla con cualquier espera de 0. En 6 corridas, encontró el error todas las veces.

Los otros dos, memoria reservada por el tamaño anunciado y un envío que se bloquea, se encontraron enseguida.

**La revisión.** `/ponytail-review` corrió antes del pull request, y encontró cuatro cosas, todas corregidas:

- El contrato de `ask` solo hablaba de su final. Un cuerpo que mandaba el pedido para siempre, sin volver nunca, pasaba el build. Ahora el contrato también vale en cada llamada, algo que el bucle sin fin del pull request 5 también va a necesitar. El mismo cuerpo se rechaza. La especificación solo quedó más fuerte.
- Este diario decía que nada se mueve después del límite de tiempo. El límite se verifica antes de cada espera, así que una última llamada puede venir justo después de él.
- 39 pruebas no tenían un comentario propio, el mismo error del pull request 2.
- Una opción del test y algunos nombres importados no se usaban.

**Lo que se trabó.** La primera versión del test se quedó parada: un servidor que nunca lee no ve salir al cliente. Se interrumpió después de 3 min 33 s. Ahora los 34 casos tardan menos de 3 segundos, cuatro a la vez. Y la primera medida de memoria medía Python, y no el cliente, porque un proceso empieza con el pico del que lo creó.

En la última corrida de las verificaciones, un caso falló: un servidor que nunca lee terminó después de 1,1 s. Con la máquina ocupada, falló 10 veces de 10, y con ella libre, ninguna de 8. El cliente estaba bien: desde su primera llamada hasta el final, tardó 1,0 s en todas. El test también contaba el tiempo que el programa tarda en armar un pedido de 20 MiB, antes de que empiece el límite. Ahora cuenta desde la primera llamada.

El CI rechazó el primer envío: `check_client.py` no tenía un test propio, y la cobertura bajó al 84%. Los tests en Python no se habían corrido en esta máquina antes del envío. Ahora un cliente pequeño en Python toma el lugar del que tiene la prueba formal. El correcto pasa los 34 casos, y nueve incorrectos se rechazan, cada uno por su motivo.

## Pull request 4: conectarse, y las primeras preguntas

24/12/2026. El cliente se conecta, verifica que el broker puede servir la partición, y pregunta dónde empieza y termina el log. La [decisión 25](../adr/0025-how-a-connection-opens-and-closes.es-419.md) tiene las reglas.

**La especificación vino primero**, y la aprobación cambió cinco puntos: el `RST` después de un socket conectado a sí mismo, la lista vacía de un broker antiguo con el error 35, el puerto 0, las tres respuestas de un `connect` que no espera, y errores que dicen en qué paso fue. El último vino de una pregunta del mantenedor: rechazada, sin respuesta, y "se abre y se corta" tienen causas distintas.

**Las pruebas formales, las leyes y el programa de test tardaron 22 minutos**, desde el commit de la especificación hasta el siguiente. De los objetivos, 41 necesitaron una respuesta a mano. Cinco hechos sobre las reglas están probados sin código, y todos cuentan llamadas a `close`: una conexión que se abre no tiene ninguna, y todo camino que falla tiene una sola, o ninguna si Linux no dio un socket. `locate`, que siempre termina la conexión, también tiene una.

**Cada pregunta, y qué la responde.** Los tests son los 51 casos de `scripts/check_connect.py`, un broker falso en la misma máquina. `strace` da las respuestas de Linux que ningún servidor puede provocar, y `gdb` cambia la respuesta de un `connect` que se hizo de verdad:

| Pregunta | Con prueba formal | Solo con tests | Suposición |
|---|---|---|---|
| `connect` nunca se queda trabado | el socket tiene `SOCK_NONBLOCK`, `connect` se llama una vez, y ninguna espera empieza después de los 10 segundos | listo enseguida, en curso, `EINTR`, y un servidor que nunca acepta: sale en 10 s | que `poll` despierta a tiempo |
| Qué paso falló | cada error tiene su paso y su API | rechazada, sin respuesta, abierta y cortada, y cerrada o cortada en cada uno de los tres pedidos | que `SO_ERROR` es cómo terminó |
| Un `close` en cada error | uno solo, como última llamada; un programa que olvida la conexión no compila | 14.000 conexiones, 5.000 de ellas rechazadas, con lugar para 32 descriptores: ninguno quedó abierto | que `close` lo libera también con un error |
| Conectado a sí mismo | se compara su propia dirección, y `SO_LINGER` viene antes del `close` | provocado de verdad, y un servidor tomó el puerto enseguida | que `SO_LINGER` con 0 libera el puerto |
| El número de la respuesta | comparado en cada pedido, desde 1, uno más cada vez | un número equivocado en cada uno de los tres | nada |
| Versiones | se verifican las cuatro, y el error dice la API y las versiones | demasiado nueva, ausente, error 35 con versiones y sin ninguna | lo que manda un Kafka antiguo |
| Metadata | los códigos de error vienen antes de la regla del líder | códigos 3 y 5 con dos `brokers` y sin líder; dos `brokers`, ninguno, otro líder | que el único broker de la lista es el nuestro |
| ListOffsets | qué `offset` se pide, y que la segunda pregunta solo viene después de una primera buena | el comienzo, el final, uno negativo, un error en cada uno | que el `offset` es el del log |

Como antes, que el cliente termina solo tiene tests: una prueba formal necesita un reloj que avanza.

**Con un Kafka 4.4.0 de verdad**, en un contenedor hecho para esto y eliminado: un tópico que no existe da el código 3, un log con 4 `records` borrados empieza en 4, un `offset` por debajo de él da `4 to 10: 1 gone`, y 2.000 conexiones seguidas no dejaron ningún descriptor abierto. La respuesta a una versión desconocida de ApiVersions ahora está en `testdata/`: error 35, con las versiones de 0 a 5.

**El caso extraño, conectado a sí mismo.** Se puede provocar: un cliente que intenta un puerto del rango de Linux, sin nadie ahí, lo consigue después de cientos o miles de intentos. Solo pasó en puertos pares, porque `connect` empieza por ellos.

**Roto a propósito**, 51 errores, cada uno solo en una copia, juzgados por `bazel build`, todos rechazados, y una copia sin romper pasó. Donde el rechazo venía solo de un nombre que había cambiado, el error se plantó de nuevo con otra forma. Uno de ellos sigue así: una espera que ignora que el socket está listo. Los 51 son:

- **Conectarse:** un `connect` que espera; sin `SOCK_CLOEXEC`; `EINTR` que lo termina, o que llama a `connect` de nuevo; un éxito inmediato tomado como error; un rechazo que sigue a la espera; sin límite de tiempo; esperar bytes y no la conexión; un error solo que espera de nuevo; intentar para siempre.
- **Después de la espera:** `SO_ERROR` no pedido, pedido dos veces o ignorado; el nombre no pedido, nunca igual, igual para cualquier dirección, o comparado con otro puerto.
- **Cerrar:** ningún `close` después de un `connect` que falló, de un pedido que falló o de una respuesta rechazada; dos de ellos; uno después de una respuesta buena; cerrar para siempre; un `close` que no hace nada; sin `SO_LINGER`, o con esa opción apagada.
- **Errores:** un pedido contado como `connect`, y al revés; otra API; el número de la respuesta no verificado; el mismo número en todos los pedidos.
- **Preguntas:** ApiVersions no preguntado; Fetch no verificado; una versión por encima de la mayor aceptada; un rango que nadie dijo; dos `brokers` aceptados; otro líder; el líder antes del código; un código por debajo de 0 que se acepta; otra partición; el `offset` -1; el comienzo preguntado dos veces; 100 segundos en cada paso; el puerto 0.
- **El segundo decodificador:** la versión menor en el lugar de la mayor; un byte que sobra al final; una API que falta; una lista vacía como error.

**Rompiendo también los tests.** Tres errores se plantaron en la especificación y en el código a la vez, para que solo el test pudiera verlos: sin `RST`, `EINTR` que termina el `connect`, y 5 segundos en lugar de 10. Encontró los tres.

**La revisión.** `/ponytail-review` corrió antes del pull request, y no encontró ninguna regla equivocada. Encontró 19 definiciones sin comentario propio y unas 30 importaciones sin uso, los mismos errores de antes, ahora corregidos. También encontró que un error de la lista, intentar para siempre, se había rechazado por una equivocación al plantarlo. Se plantó de nuevo, y se rechazó por el motivo correcto.

**Qué se trabó.**

- El caso del socket conectado a sí mismo falló una vez: el servidor no pudo tomar el puerto. El cliente estaba bien. Un cliente de otro caso tenía ese puerto por casualidad, y lo dejó ocupado por un minuto, como es normal. Ahora el caso corre primero, en un puerto libre.
- El test decía que el cliente cerraba dos veces. Estaba contando el socket que el programa de test abre al final, para ver si el descriptor es el mismo.
- Una captura nueva en `testdata/` rompió un test de la herramienta de captura, que sabía cuántas eran. La suite completa, corrida antes del push, lo mostró.

## Pull request 5: el bucle

24/12/2026. El cliente lee, entrega los `records`, espera, intenta de nuevo y termina. La [decisión 26](../adr/0026-the-loop-tries-again-tells-and-ends.es-419.md) tiene las reglas.

**La especificación vino primero**, y la aprobación sumó cuatro cosas: un test del mayor riesgo, de punta a punta; una espera interrumpida que continúa; el SIGTERM en la espera de un `TryAgain`; y una cuota que dice que es una cuota.

**La prueba formal tardó 12 minutos**, del commit de la especificación al siguiente, y todavía no servía para nada. El contrato del bucle decía qué llamadas al sistema hace. En Rattle, eso prohíbe cualquier función que haga otras, como una que guarda en un archivo, y no se podía escribir ningún programa de test. Diez minutos más dieron a cada función que llama a Linux un segundo contrato, sin lista de llamadas. El bucle usa ese. Dice menos de lo que parecía, como cuenta el final de esta sección.

**Qué responde cada pregunta.** Los tests son los 40 casos de `scripts/check_run.py`, un broker falso en la misma máquina:

| Pregunta | Con prueba formal | Solo con tests | Supuesto |
|---|---|---|---|
| No se salta ningún registro | cada entrega es exactamente lo que daría una respuesta bien formada a un pedido desde ese `offset`, y el `offset` guardado solo avanza con una respuesta de la función | que la respuesta es la que mandó Kafka; nada perdido, repetido o fuera de orden, con el programa muerto | que Kafka manda todo lo que tiene, y que la función guardó lo que dice |
| Cuánto duran las esperas | la regla, para cada falla | de 100 ms a 5 s en secuencia; de vuelta a 100 ms solo después de un Fetch bueno; una cuota de 1,5 s, y una de 90 s que espera 30 | que `poll` despierta a tiempo |
| Los 60 segundos de "no existe" | la regla, para una hora que el reloj podría dar | que la hora es la que dio el reloj; se detuvo a los 61 s más o menos, y no cuando hubo en el medio una conexión perdida o un Fetch bueno | que el reloj avanza |
| El SIGTERM se ve | una espera termina con la señal, si `poll` la muestra | nueve momentos, del `connect` a la espera de un `TryAgain` | que `poll` la muestra |
| El programa se entera | que la espera de cada evento sigue la regla, para algún ritmo | que esa es la espera que viene después; un `close` y un evento para cada conexión | nada |
| Por qué terminó | solo para la configuración rechazada | el motivo, en cada caso | nada |

**El mayor riesgo: un `offset` por delante de los datos.** El programa de test guarda los `records` y el `offset` en un archivo nuevo, y después lo renombra sobre el anterior, así que el archivo tiene los dos o ninguno. Un broker corta dos de cada tres conexiones, con batches de control en el log y un `TryAgain` en medio de los `records`. El programa muere con `kill -9` y empieza de nuevo desde el `offset` que está en el archivo:

- **Al azar:** 977 muertes en una ejecución, en 135 logs enteros y 1.192 conexiones, con la máquina ocupada.
- **Antes de cada llamada al sistema:** 52 de ellas, una por vez, del primer `socket` al último `rename`.

Nada se perdió, se repitió ni salió de orden. El que muere es el programa, no la computadora: lo que un corte de energía deja en el archivo no se probó.

**El test estaba mal, y un error plantado lo mostró.** La primera versión decía que mataba el programa antes de cada una de 21 llamadas. Un programa que guardaba el `offset` antes de los `records` pasó. `strace` cuenta las llamadas de cada nombre por separado, así que pedir la quinta de cualquier nombre mataba en el primer nombre que llegara a cinco, y nunca en el `rename`. Ahora cada muerte tiene un nombre y un número, y el mismo error aparece en 18 de ellas.

**Roto a propósito**, 42 errores, cada uno solo en una copia, juzgados por `bazel build`, todos rechazados al final. Donde el rechazo venía solo de un nombre, el error se plantó de nuevo con otra forma. Uno pasó al comienzo: un error del reloj tomado como 0. La regla de los 60 segundos aceptaba cualquier hora. Ahora acepta una que el reloj podría dar, y el error se rechaza, pero solo porque la prueba formal escrita ya no cierra. El contrato no lo prohíbe: otra prueba formal podría inventar la respuesta del reloj. Los errores son:

- **`Offsets`:** el guardado o el pedido avanza sin respuesta; es el de todos los `records` después de un `Stop` o de un `TryAgain`; se queda atrás después de un `Saved`; se pierde después de un `Stop`; el próximo pedido sale del anterior, o de otro número; el fin del log en lugar del comienzo; el comienzo olvidado.
- **`Records`:** lo que quedó de un `TryAgain` saltado, o todo entregado de nuevo; la pérdida del primero; uno de más saltado; una lista vacía; un comienzo equivocado.
- **Configuración:** partición -1 y `offset` -1 aceptados.
- **Esperas:** 50 segundos en lugar de 5; una que nunca crece; ninguna; una cuota con la espera usual, o con la mitad del tiempo, o que detiene al cliente; 6 segundos o dos minutos en lugar de los 60; una cuenta que sigue después de otra falla; medio segundo, o hasta 60, para la función.
- **Finales:** una señal ignorada en una espera o intentada de nuevo; un error de la espera ignorado; un error del reloj tomado como 0, u otra hora en lugar de la que dio; un defecto intentado de nuevo; el socket conectado a sí mismo como fin; el error 1 como cualquier otro código; un Fetch sin más tiempo del que Kafka puede tardar.
- **La propia especificación, más débil de cinco formas:** `records` permitidos entre lo que está guardado y el próximo pedido; un paso por encima de una respuesta que empieza después; un `offset` que dio otra respuesta; una entrega a la que le faltan `records`, o de una respuesta que empieza después de ella. Una de estas se había rechazado solo por un nombre cuando se mostró la especificación.

**Rompiendo también los tests.** Lo que la prueba formal no dice se rompió en siete programas que ella acepta, y el test los descubrió todos: la espera de vuelta a 100 ms después de la conexión, de ApiVersions, de Metadata, de ListOffsets y de una cuota; el fin contado dos veces; y el `offset` guardado antes de los `records`.

**La revisión.** `/ponytail-review` corrió antes del pull request. Encontró que el texto de `run` prometía el motivo del fin como si tuviera prueba formal. El contrato solo lo tiene para la configuración rechazada, y ahora el texto lo dice. El orden de siempre vino antes: comentarios que faltaban y nombres importados sin uso.

**La revisión intentó engañar a la prueba formal, y lo logró.** Las pruebas formales pasaron, los tests pasaron, 42 errores plantados fueron rechazados, y el pull request estaba abierto. Entonces la revisión de quien mantiene el proyecto no rompió el código. Tomó el contrato y buscó una mentira que aceptara. Encontró una respuesta que nunca existió.

- **Cómo.** El contrato sin la lista dice que puede haber llamadas a Linux que dan ese resultado. No dice que se hicieron. Entonces la revisión las inventó: un reloj, una espera, un `sendto`, y un `recvfrom` con los bytes de una respuesta escrita en Python, con un batch de control en el `offset` 7. La prueba formal las aceptó, y el `offset` 7 quedó saltado sin nada de Kafka.
- **Qué rompió.** Dos leyes decían que no se salta ningún registro si Kafka es honesto. "Honesto" hablaba de toda respuesta que el contrato permite, también de las inventadas, así que era falso para cualquier log con un registro en ese `offset`. Una ley que parte de algo falso no prueba nada. El build pasaba igual.
- **Qué cambió.** Honesto ahora habla de cada respuesta que se usó, una por una, y las dos leyes se probaron de nuevo. Los textos prometían que los `records` vinieron de Kafka y que la hora vino del reloj. Ahora dicen lo que tiene prueba formal, y dejan el resto para los tests y la lectura del código. El código no cambió.
- **Qué queda.** `a_clock_that_nobody_read`, en `lemmas/LineLaws.antt`, prueba que un reloj que nadie leyó puede dar 0. Está ahí para mostrar el límite de ese contrato.

Un error plantado pregunta si esta prueba formal todavía sirve para otro programa. No pregunta si el contrato acepta una mentira. Para eso, alguien tiene que intentar probar la mentira.

**Qué se trabó.**

- `strace` no podía hacer fallar el reloj: el programa lo lee de una memoria que Linux comparte, el `vDSO`, sin llamada al sistema. `gdb` esconde esa memoria al comienzo, y entonces el reloj es una llamada como las otras.
- Un cliente que olvida la conexión no se pudo plantar: no compila.
- Con la máquina muy ocupada, un caso con un puerto donde nadie escucha falló: otro programa tomó el puerto entre dos pasos del test. Ahora es un solo paso.
- Después de un log que termina en un batch de control, el test esperaba para siempre: la función nunca recibe ese batch, así que el `offset` del archivo queda antes de él, como dice la decisión 17.

## Pull request 6: un Kafka real

24/12/2026. Ninguna prueba formal dice que las respuestas vinieron de Kafka: el contrato del bucle no lo promete. Es en este pull request donde eso se ve. `scripts/check_kafka.py` levanta cinco copias de Kafka 4.4.0 solo para él, ejecuta el programa de prueba contra ellos, y compara lo que guardó con lo que leyó otro: `librdkafka`, el cliente en C detrás del paquete de Python. El `offset`, la hora, la clave, el valor y los encabezados tienen que ser iguales, y cada valor tiene un número al azar de esa ejecución. La biblioteca del cliente no cambió, solo dos de sus textos.

**Un reconocimiento vino antes de la especificación**, con un Kafka descartable. Cambió la especificación en tres puntos: un batch mayor que la ventana de la cuota nunca viene; un broker real acepta un batch con la diferencia 0 en todos los `records`; y los `records` de una transacción abortada se entregan, lo que ninguna decisión decía. El mantenedor aprobó la especificación con cinco agregados. La [decisión 27](../adr/0027-records-of-aborted-transactions-come-too.es-419.md) es nueva, y las decisiones [21](../adr/0021-how-long-to-wait-and-when-to-stop.es-419.md) y [23](../adr/0023-what-the-client-checks-and-hands-over.es-419.md) ahora dicen lo que se vio en un test donde decían lo que se leyó en el código. El Kafka real no contradijo ninguna decisión.

**Lo que se vio**, en 14 casos y unos 80 segundos:

| Caso | Resultado |
|---|---|
| Un tópico entero de 3.000 `records`, y uno de 600 con la hora del log | Iguales, con un batch por encima de `partition_max_bytes` en cada uno. 5 de 7 respuestas, y 1 de 3, terminaron en medio de un batch |
| Kafka detenido o muerto, con el cliente leyendo o esperando | Iguales después de ocho caídas, con un producer que nunca se detuvo |
| El cliente muerto al azar mientras el log crece | 689 muertes, en 461 `offsets`, sobre 20.613 `records`: nada perdido, repetido o fuera de orden |
| Una cuota de 10 kB por segundo | 300 kB en batches pequeños llegaron en 47 segundos. Un batch de 200 kB no vino en 60, y vino después de que la cuota aumentó |
| Un mensaje de versión 2 | Los bytes vienen como son, la función se detiene en él, y una nueva ejecución se detiene en el mismo `offset` |
| Todo `offset_delta` en 0 | El cliente se detiene, y sigue desde el próximo `offset` a mano |
| Un `offset` borrado, uno que se llevó la retención, y uno después del final | Error 1, con los números correctos. El propio final no es un error |
| Un tópico que no existe | Se lee si nace después de 20 segundos. Si no, el cliente se detiene después de 61, y no crea ningún tópico, en un broker que crea uno para quien lo pida |
| Transacciones, y un tópico compactado | Los `records` abortados y abiertos vienen, los batches de control no. Los huecos y un batch vacío no cambian nada |
| SIGTERM con el Fetch en el broker, 20 veces | El programa termina en 4 ms como máximo, con el `offset` correcto |
| `gzip`, `snappy`, `lz4` y `zstd` | El cliente se detiene y dice que el batch está comprimido. Con `compression.type=uncompressed` en el tópico, el broker descomprime, y todo llega |

**¿De quién es el error?** Después de una caída, el cliente ve el error 104, una conexión que se corta. El mantenedor pensó que venía del `proxy` de Docker, que acepta la conexión antes de que Kafka esté en pie. Así que cada caída se ejecutó dos veces, una por el `proxy` y una en la red del host:

| | Por el `proxy` | En el host |
|---|---|---|
| Primer error, después de una parada limpia | Código 6 en Fetch, o conexión cerrada, de Kafka | el mismo |
| Primer error, después de `kill -9` | Conexión cerrada, porque Kafka murió | el mismo |
| Mientras Kafka está caído y volviendo | 111 con el contenedor detenido, después 104 o cerrada, del `proxy` | solo 111 |

La hipótesis era correcta. Un cliente en la misma máquina que Kafka, sin un contenedor entre los dos, no vería el 104 mientras Kafka vuelve. En el momento de la muerte, el propio Kafka todavía puede cortar una conexión. Todos esos errores se intentan de nuevo, como dice la decisión 21.

**En un batch comprimido, ¿cuál es el `offset` correcto?** Si los `records` buenos anteriores ya estaban guardados, el cliente se detiene exactamente en el batch. Si todo vino en una sola respuesta, nada de ella se entrega, y el error tiene el `offset` que se pidió, no el del batch malo. Es la regla de la decisión 23, "un defecto, ningún record", y nada se pierde. Quien busca el batch tiene que mirar desde ese `offset` en adelante.

**Los `records` de una respuesta vienen juntos.** Con los mensajes de versiones 1, 2 y 1 en tres batches, la función igual recibió los tres en una llamada, porque vinieron en una respuesta. Se detiene en el segundo, no guarda nada del tercero, y nadie la llama de nuevo.

**El test estaba mal, una vez más.** La primera versión decía que Kafka caía con el cliente leyendo, y pasaba. No estaba leyendo: los 300 `records` habían salido en un solo batch, así que el cliente ya los tenía todos. Lo delató el tiempo, 173 segundos en lugar de 60, a la espera de llamadas que nunca venían. Ahora los `records` van en batches de 5, y el propio caso verifica que el cliente estaba en medio de ellos.

**Roto a propósito.** Cuatro errores en el programa de prueba, que la prueba formal acepta, y todos se detectaron: un record perdido, uno repetido, un byte cambiado en la clave de un encabezado, y el `offset` escrito antes de los datos. El formato del archivo cambió, así que `check_run.py` se ejecutó de nuevo: 40 de 40 casos, y los siete programas rotos del pull request 5 se siguen detectando. La CI no puede compilar el cliente. Ejecuta los mismos 14 casos, con un Kafka real y un cliente pequeño en Python, y 11 copias equivocadas de ese cliente, que se tienen que rechazar una por una.

**La revisión.** `/ponytail-review` encontró que el caso de las muertes podía pasar sin mostrar nada: con un cliente que tardaba 1,4 segundos en abrir, casi la mitad de las muertes venía antes de que guardara algo. Ahora el test cuenta los `offsets` en los que murió el cliente, y no las muertes. La revisión también encontró que el script dejaba su Kafka en ejecución cuando recibía un SIGTERM.

**Un cambio en la especificación.** Decía que `strace` confirmaría que el Fetch había salido y que nada había vuelto. Lo hace un intermediario: un programa pequeño entre el cliente y Kafka, que no cambia nada y guarda los bytes de cada lado. No retrasa al cliente, muestra los batches cortados, y funciona en la CI.

**Qué se trabó.** La primera ejecución en la CI falló en el caso de las caídas, por el `proxy`, después de una parada limpia. El cliente había guardado exactamente lo que estaba en el log. El que no mandó todos sus `records` en 60 segundos fue el producer del test. No volvió a pasar en 24 caídas en el mini PC, 14 de ellas con poca CPU, así que la causa todavía no se conocía: está en la próxima sección. `librdkafka` espera 60 segundos por un pedido perdido, tanto como el test, así que ahora espera 10. Si falla de nuevo, el test dice cuántos `records` quedaron, y los errores.

**Lo que esto no muestra.** Es un test, no una prueba formal. No se probó: un corte de energía, en el cliente o en el broker, que puede perder `records` que el cliente ya leyó y dar sus `offsets` a otros; otras versiones de Kafka; más de un broker; una red de verdad; un disco lleno; y días de ejecución.

## Después del pull request 6: el producer que quedó mudo

2026-12-24. **El test de nuestro cliente encontró un defecto en nuestro producer.** La CI de `main` falló justo después del merge del pull request 6, en el mismo caso de la primera vez: Kafka detenido de forma limpia, 302 `records` en el log, y 324 que el producer del test nunca mandó.

**La hipótesis estaba mal.** En el pull request 6 culpamos a un pedido perdido en el `proxy` de Docker, por el que `librdkafka` espera 60 segundos. Esta vez no había `proxy`, porque el caso estaba en la red del host, y la espera ya era de 10 segundos. La lista de errores estaba vacía.

**La causa.** Un Kafka que se está deteniendo puede responder Metadata sin ningún broker, y sin nadie que lidere el tópico. `librdkafka` 2.16.0 toma eso como una respuesta buena y quita el único broker que conoce. Después, según una carrera, nunca más se conecta. Su log interno repite `no usable brokers`, y el programa no se entera de nada. Es la [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301) de la biblioteca, todavía abierta.

**Lo que se vio**, en dos máquinas:

| Dónde | Cuántos quedaron mudos |
|---|---|
| Otra máquina, un Kafka real | 1 de cerca de 680 |
| Otra máquina, un broker falso que da esa respuesta, CPU ocupada | 17 de 80, y ninguno volvió en unos 6 minutos |
| El mini PC, un broker falso, CPU ocupada | 23 de 24, sin ninguna conexión en 75 segundos |
| El mini PC, lo mismo, CPU libre | 0 de 24 |

El primer broker falso del mini PC se iba en la primera pregunta de un producer nuevo, y no mostró nada, 0 de 80. El producer tenía que estar escribiendo ya, y recibir antes el error 6, como con un Kafka real. La opción de la biblioteca para este caso, `metadata.recovery.rebootstrap.trigger.ms`, no ayudó. Un `Producer` nuevo en el mismo proceso siempre ayudó.

**Lo que esto quería decir para el proyecto.** El producer de los terremotos podía quedar mudo después de un reinicio de Kafka hasta que alguien lo reiniciara, solo con una línea en su log que decía que Kafka todavía no tenía todos los eventos. Ahora cambia a un `Producer` nuevo cuando pasan 30 segundos sin respuesta ([decisión 11](../adr/0011-confluent-kafka-for-the-producer.es-419.md)). En el mini PC, en la misma carrera, 20 de 24 quedaron mudos. Los 20 mandaron todo en la lectura siguiente, cada mensaje una vez. La revisión del mantenedor hizo lo mismo en otra máquina: 16 de 80 quedaron mudos, y los 16 mandaron todo en la lectura siguiente.

Eso deshace una elección de la [Fase 1](phase-1.es-419.md): un mensaje sin respuesta seguía en camino, para no ir dos veces. Ahora puede ir dos veces, y el consumer tiene que ignorar el segundo, como ya tenía que hacerlo después de un reinicio.

**Los tests.** Quedar mudo es una carrera, así que ningún test espera por ella. Un broker falso rechaza todo hasta que haya un segundo producer, y otro guarda su respuesta hasta que el primero se haya ido. Los dos tests fallan con el código de antes. En `check_kafka.py`, si el producer del test queda mudo, uno nuevo escribe y el caso lo dice. El log todavía tiene que terminar con un `record` escrito después de la caída, y el cliente todavía tiene que tener exactamente lo que está en el log.

**Lo que no está probado.** La CI no guarda el log interno de la biblioteca. Allí las señales son las mismas, pero nadie vio la causa. Nada sobre el producer tiene una prueba formal, y la carrera solo se vio en tests.

## Pull request 7: el fin de la fase

2026-12-24. Notas de laboratorio, en orden.

**El punto ciego es más grande de lo que escribimos.** La [decisión 22](../adr/0022-where-the-client-connects-and-starts.es-419.md) hablaba de un tópico borrado y hecho de nuevo. La revisión del mantenedor en el pull request 6 vio lo mismo cuando Kafka pierde el final del log. Los dos se repitieron aquí antes de escribir una palabra, tres veces cada uno, siempre con el mismo resultado:

| | Mientras el log es más corto que el offset guardado | Después de que crece más allá |
|---|---|---|
| Tópico hecho de nuevo, offset guardado 5 | 3 `records`: error 1, `out of range 0 to 3` | 8 `records`: solo vinieron los del 5, el 6 y el 7, sin aviso |
| Un log cortado de 10 `records` a 8, offset guardado 10 | Error 1, `out of range 0 to 8` | 4 más: vinieron los del 10 y el 11. Los nuevos del 8 y el 9 nunca vinieron |

El log se cortó a mano, con Kafka muerto, y Kafka aceptó el archivo. Parece un corte de energía, pero no lo es.

**Queda para la Fase 5.** El consumer tiene que decidir qué hace con este punto ciego, ya que su offset está en PostgreSQL y puede sobrevivir a un Kafka que se hizo de nuevo. El producer también tiene una parte en esto: recuerda, en la memoria, lo que Kafka confirmó. Si Kafka después pierde el final del log, el producer no manda esos eventos otra vez hasta que lo reinicien. Eso viene de la lectura de su código. Nadie lo probó con tests.

**La auditoría.** La `/ponytail-audit` de todo el proyecto no encontró ningún bug en el cliente, y encontró otras ocho cosas, todas arregladas aquí:

1. Las decisiones 19 y 20 hablaban de valores por omisión. El cliente no tiene ninguno: quien usa los escribe todos. Las decisiones ahora los llaman recomendados. El código no cambió.
2. La decisión 17 decía que el loop nunca termina. Desde la decisión 26, termina.
3. Los README, la página de inicio y la arquitectura decían que todavía no había cliente.
4. El texto de `ask` esperaba un tipo que existe desde el pull request 4.
5. Treinta y un nombres importados en las pruebas formales de la Fase 2 no se usaban. Sin ellos, todo sigue probado.
6. Cinco definiciones del codec no tenían un comentario propio.
7. Las métricas tenían 10 líneas de menos en las pruebas formales del cliente, y una suma de errores plantados que no cerraba. Ahora es la suma de las listas de esta página.
8. `check_kafka.py` decía que tarda dos minutos. Tarda unos 80 segundos.

**Un test que dejó pasar un error.** La revisión del arreglo del producer plantó uno más: un segundo `Producer` creado solo con la dirección, y por lo tanto sin idempotencia. Los tests pasaron. Ahora el test compara las configuraciones de los dos, y lo rechaza.

**Con cachés vacíos,** con 4 procesos, todo lo que hay en `rattle/` tardó 6 min 19 s en probarse, y 2 s en los tests. Las dos carpetas ocuparon 16 GiB. En la Fase 2 fueron 5 min 46 s y 2 s, sin el cliente.

## La fase entera

Desde el merge anterior a cada pull request hasta su último commit. El tiempo incluye la espera de la aprobación de cada especificación por el mantenedor.

| # | Qué | Inicio, UTC | Último commit | Tiempo |
|---|---|---|---|---|
| 1 | El reconocimiento y las decisiones | 16:11 | 17:05 | 54 min |
| 2 | Las reglas, sin IO | 17:09 | 17:46 | 37 min |
| 3 | Un mensaje entero, de ida y vuelta | 17:50 | 18:42 | 52 min |
| 4 | Conectarse, y las primeras preguntas | 18:49 | 19:44 | 55 min |
| 5 | El loop | 20:03 | 22:06 | 2 h 04 min |
| 6 | Un Kafka real | 22:17 | 23:23 | 1 h 06 min |
| | El producer que quedó mudo | 00:55 | 01:43 | 48 min |
| 7 | El fin de la fase | 01:46 | | |

En total, unas 7 h 15 min en las siete primeras líneas.

| | `client` |
|---|---|
| Programa | 2.538 |
| Tests en Rattle, y los tres programas para los tests | 968 |
| Especificación | 1.670 |
| Prueba formal | 4.979 |
| Roturas a propósito, rechazadas por la prueba formal | 164 |
| Roturas a propósito donde la prueba formal no dice nada, vistas por los tests | 18 |

**Lo que las pruebas formales no vieron**, y quién lo vio:

- **`Records` saltados después de un `TryAgain`.** El primer contrato del prototipo solo pedía que cada offset estuviera dentro de los límites. Un error plantado lo mostró.
- **Un pedido enviado para siempre.** El contrato de `ask` solo hablaba del final, y un cuerpo que nunca termina pasó. Lo encontró la revisión.
- **Una respuesta que nunca existió.** El contrato del loop acepta una que la prueba formal inventó, y dos leyes partían de algo falso, así que no probaban nada. Lo encontró la revisión del mantenedor. Las leyes se arreglaron, y el límite del contrato queda, por escrito.
- **Un tópico hecho de nuevo, o un log cortado.** El cliente no puede verlo, y ningún contrato podría: es sobre Kafka, y no sobre nuestro código. El reconocimiento leyó el primero en el protocolo, y la revisión encontró el segundo.
- **Un producer que queda mudo.** Está en Python y no tiene prueba formal. Lo encontraron los tests del cliente, al fallar por el motivo equivocado.

Y los tests también se equivocaron, al menos cinco veces: una muerte antes de cada llamada que no era antes de todas, una espera redondeada hacia abajo que nadie veía, un cliente quieto cuando debía estar leyendo, muertes antes de guardar algo, y configuraciones que nadie comparaba. Lo que los mostró fue un error plantado contra el test, la revisión, o un tiempo que no tenía sentido.
