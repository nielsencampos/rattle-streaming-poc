# 21. Cuánto esperar, qué intentar de nuevo y cuándo detenerse

[English](0021-how-long-to-wait-and-when-to-stop.md) · [Português (Brasil)](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El cliente tiene que separar un problema que pasa de uno que no pasa. El código de Kafka 4.4.0 tiene dos respuestas. Cada error tiene una clase que dice si se puede intentar de nuevo, y el consumidor tiene su propia lista, en `FetchCollector`. No coinciden: según la clase, un mensaje corrupto se puede pedir de nuevo, y el consumidor se detiene en él.

Un Kafka 4.4.0 real mostró qué pasa cuando deja de estar. Detenido normalmente, primero respondió 6 a Fetch y 5 en Metadata. Tardó unos 3 segundos en volver después de un reinicio, y 12,5 después de que lo mataran. Durante el reinicio, el puerto de Docker aceptaba conexiones y las cortaba. Así que una conexión no quiere decir que Kafka volvió.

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

**Los límites de tiempo**, cada uno para una respuesta entera: 10 segundos para conectar y para cada pedido, y en Fetch 10 más que `max_wait_ms`, lo que da 15 por omisión.

**La espera antes de un nuevo intento** es la misma para una conexión perdida, un límite de tiempo y un error del broker: 100 ms, después el doble cada vez, hasta 5 segundos, sin rendirse. Después de cualquiera de ellos, el cliente conecta otra vez y empieza desde el principio, desde el mismo offset. La espera solo vuelve al comienzo después de una respuesta de Fetch sin error. Cada nuevo intento es un evento ([decisión 18](0018-the-client-reports-what-happens.es-419.md)).

**El error 1**, un offset fuera del log, también viene para uno por encima del final. Antes de detenerse, el cliente le pregunta a ListOffsets dónde empieza y dónde termina el log, y pone los dos en el error:

- Por debajo del comienzo: el offset se descartó, y la diferencia dice cuántos `offsets` se fueron.
- Por encima del final: el offset nunca existió en este log, o el log se hizo de nuevo.
- Entre los dos: el log cambió mientras tanto, y el error solo dice los dos números.

Si esa pregunta falla, por cualquier motivo, el cliente se detiene igual, sin los números y sin un nuevo intento.

## Consecuencias

- Un broker que nunca vuelve se intenta para siempre, una vez cada 5 segundos, y cada intento se avisa.
- Un nombre de tópico equivocado tarda un minuto en detener al cliente. A cambio, un tópico que todavía se está creando no lo detiene.
- Los `offsets` que se fueron no son una cuenta de `records`: la compactación y los batches de control dejan huecos.
- Con un cliente y un broker, la espera no necesita una parte aleatoria, que el cliente del propio Kafka tiene.
- Que un offset bueno nunca recibe el error 1 mientras Kafka vuelve se vio en un reinicio y en una muerte. No está probado formalmente.
