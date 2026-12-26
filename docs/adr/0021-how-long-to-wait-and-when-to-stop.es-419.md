# 21. Cuánto esperar, qué intentar de nuevo y cuándo detenerse

[English](0021-how-long-to-wait-and-when-to-stop.md) · [Português (Brasil)](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El cliente tiene que separar un problema que pasa de uno que no pasa. El código de Kafka 4.4.0 tiene dos respuestas. Cada error tiene una clase que dice si se puede intentar de nuevo, y el consumidor tiene su propia lista, en `FetchCollector`. No coinciden: según la clase, un mensaje corrupto se puede pedir de nuevo, y el consumidor se detiene en él.

Un Kafka 4.4.0 real mostró qué pasa cuando deja de estar. Detenido normalmente, primero respondió 6 a Fetch y 5 en Metadata. Tardó unos 3 segundos en volver después de un reinicio, y 12,5 después de que lo mataran. Durante el reinicio, el puerto de Docker aceptaba conexiones y las cortaba. En la red del host, sin el `docker-proxy`, se rechazaron hasta que Kafka volvió. Así que una conexión no quiere decir que Kafka volvió.

## Opciones

- **Seguir la clase de cada error**, o **seguir la lista del consumidor.**
- **Volver la espera al comienzo después de una conexión**, o **solo después de una respuesta buena.**

## Decisión

**Los errores**, como los trata el consumidor, salvo el 3 y los desconocidos en ListOffsets, que él intenta para siempre:

| Qué hacer | Códigos de error |
|---|---|
| Intentar de nuevo | 5, 6, 9, 56, 74, 75, 78 y -1 |
| Intentar de nuevo por hasta 60 segundos, y después detenerse | 3, el tópico o la partición no existe |
| Detenerse | 1, 2, 17, 29, 35, 76 y cualquier otro |

**Una respuesta que llega entera, pero equivocada**, detiene al cliente sin un nuevo intento, porque vendría la misma respuesta o algo está roto. El error dice qué caso fue, y el offset, si ya hay uno:

- El `correlation_id` no es el del pedido.
- El decodificador rechaza los bytes: un CRC equivocado, un batch comprimido, bytes que sobran al final.
- Hay un batch cortado y ninguno entero.
- Un tópico o una partición que no se pidió, o una que se pidió y falta.

Una respuesta que se corta a la mitad, porque la conexión cayó o se acabó el tiempo, es una conexión perdida: el cliente lo intenta de nuevo.

**La excepción es una cuota.** Cuando un cliente se pasa de una, Kafka responde a Fetch sin error, sin ningún tópico y con un `throttle_time_ms` mayor que 0. Quiere decir "espera y pide de nuevo". Solo esa respuesta exacta se intenta de nuevo, como un error del broker que pasa. La espera es la mayor entre la normal y el `throttle_time_ms`, hasta 30 segundos, porque el número viene de la red. No cuenta como respuesta buena. Su evento dice que fue una cuota, el `throttle_time_ms` que vino y cuánto va a esperar el cliente, para que no parezca una caída de Kafka.

**Los límites de tiempo**, cada uno para una respuesta entera: 10 segundos para conectar y para cada pedido, y en Fetch 10 más que `max_wait_ms`, lo que da 15 con el valor recomendado.

**La espera antes de un nuevo intento** es la misma para una conexión perdida, un límite de tiempo y un error del broker: 100 ms, después el doble cada vez, hasta 5 segundos, sin rendirse. Después de cualquiera de ellos, el cliente conecta otra vez y empieza desde el principio, desde el mismo offset. La espera solo vuelve al comienzo después de una respuesta de Fetch sin error. Cada nuevo intento es un evento ([decisión 18](0018-the-client-reports-what-happens.es-419.md)).

**El error 1**, un offset fuera del log, también viene para uno por encima del final. Antes de detenerse, el cliente le pregunta a ListOffsets dónde empieza y dónde termina el log, y pone los dos en el error:

- Por debajo del comienzo: el offset se descartó, y la diferencia dice cuántos `offsets` se fueron.
- Por encima del final: el offset nunca existió en este log, o el log se hizo de nuevo.
- Entre los dos: el log cambió mientras tanto, y el error solo dice los dos números.

Si esa pregunta falla, por cualquier motivo, el cliente se detiene igual, sin los números y sin un nuevo intento.

## Consecuencias

- Un broker que nunca vuelve se intenta para siempre, una vez cada 5 segundos, y cada intento se avisa.
- Con una cuota, el cliente igual debe avanzar: el broker reduce cada Fetch a lo que cabe en la ventana de la cuota. Se vio con un Kafka real y 10 kB por segundo: 300 kB en batches de 5 kB llegaron todos, en unos 47 segundos que fueron casi solo esperas.
- Pero el primer batch viene entero, así que uno mayor que la ventana, que por omisión son unos 10 segundos de la cuota, nunca viene. También se vio: un batch de 200 kB no vino en 60 segundos, ni para este cliente ni para `librdkafka`. Quien lo opera ve solo eventos de cuota, sin fin, y ningún record. La salida es aumentar la cuota: el cliente sigue solo, desde el mismo offset.
- Un nombre de tópico equivocado tarda un minuto en detener al cliente. A cambio, un tópico que todavía se está creando no lo detiene.
- Los `offsets` que se fueron no son una cuenta de `records`: la compactación y los batches de control dejan huecos.
- Con un cliente y un broker, la espera no necesita una parte aleatoria, que el cliente del propio Kafka tiene.
- Que un offset bueno nunca recibe el error 1 mientras Kafka vuelve se vio en un reinicio y en una muerte. No está probado formalmente.
- La [decisión 25](0025-how-a-connection-opens-and-closes.es-419.md) agrega lo que pasa antes del primer `record`: una partición que no existe es como el error 3, y cada error dice en qué paso fue.
- La [decisión 52](0052-no-broker-and-no-error.es-419.md) agrega un caso más en que el cliente lo intenta de nuevo: un Metadata sin error y sin ningún broker.
