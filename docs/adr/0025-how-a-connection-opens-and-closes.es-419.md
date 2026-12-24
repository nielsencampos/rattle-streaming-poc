# 25. Cómo una conexión se abre, falla y se cierra

[English](0025-how-a-connection-opens-and-closes.md) · [Português (Brasil)](0025-how-a-connection-opens-and-closes.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

"No se conectó" esconde causas distintas. Nadie escucha en el puerto, alguien escucha y no responde, o, como hace el puerto de Docker mientras Kafka reinicia, alguien acepta la conexión y la corta. Quien lee el error necesita saber cuál de ellas fue.

También hay un caso en que Linux dice que todo está bien y no hay ningún servidor. Cuando un cliente se conecta a un puerto de su propia computadora, y Linux le da al cliente ese mismo puerto, el socket queda conectado a sí mismo. Linux solo hace esto con los puertos que da a los clientes, de 32768 a 60999 en esta máquina, así que no con el 9092. En un puerto de ese rango donde nadie escucha, hicieron falta de 279 a 20.675 intentos.

La [decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md) y la [decisión 24](0024-how-the-bytes-of-a-message-move.es-419.md) dicen qué intentar de nuevo, pero no todo lo que puede pasar antes del primer `record`.

## Opciones

- **El error:** uno solo para cualquier conexión perdida; o uno que dice en qué paso fue.
- **Un socket conectado a sí mismo:** no hacer nada, y hablar solo hasta el límite de tiempo; cerrarlo como siempre, lo que deja el puerto ocupado por un minuto; o cerrarlo con un `RST`.
- **El descriptor:** lo cierra quien llama, como pide el texto de la función; o un tipo que no se puede olvidar.

## Decisión

**Cada error dice su paso:** mientras se conectaba, con el error de Linux o el final del límite de tiempo, o después de conectarse, con el número de la API del pedido que estaba en curso. Los eventos del pull request 5 llevan lo mismo.

**Para conectarse**, el cliente llama a `connect` una vez, en un socket que nunca espera. Linux puede responder que ya se conectó, que está en curso, o `EINTR` (4), y en ese caso sigue por su cuenta. Las tres respuestas llevan a la misma espera con `poll`, de hasta 10 segundos, y después a `SO_ERROR`, que dice cómo terminó. Nunca se llama a `connect` otra vez en el mismo socket.

**Un socket conectado a sí mismo** se reconoce por su propia dirección, que es igual a la dirección a la que se conectó. El cliente lo cierra con `SO_LINGER` activado y 0 segundos, así que Linux libera el puerto enseguida y Kafka puede usarlo. Después el cliente se conecta de nuevo, como con una conexión perdida.

**La conexión es un tipo** que Rattle no deja que el programa olvide ni use dos veces. Un pedido recibe la conexión, y solo la devuelve si todo salió bien. Después de cualquier error el socket ya está cerrado, una vez.

**Otros dos errores de Linux son una conexión perdida**, además de los de la decisión 24: `ENFILE` (23), se acabaron los archivos de toda la computadora, y `EADDRNOTAVAIL` (99), no hay un puerto libre para el cliente. Los dos pueden pasar, y ninguno es nuestro. `EMFILE` (24), demasiados archivos en este programa, detiene al cliente, porque eso sería una fuga nuestra.

**Las primeras preguntas**, en este orden:

1. ApiVersions. El cliente solo sigue si el broker acepta las cuatro versiones que usa. Si no, el error dice la API, la versión que el cliente quería y las que el broker acepta.
2. Metadata, con los códigos de error antes de la regla del líder ([decisión 22](0022-where-the-client-connects-and-starts.es-419.md)).
3. ListOffsets, para el comienzo del log, si el usuario eligió eso. Después del error 1, pregunta por el comienzo y después por el final.

**Cuando el broker no conoce la versión del propio ApiVersions**, responde el error 35 en el formato de la versión 0. Un segundo decodificador lee esa respuesta. Kafka, desde la versión 2.4, pone las versiones ahí. Uno más antiguo manda una lista vacía, y entonces el error dice que el broker no informó ninguna versión.

**Una partición que Metadata no lista**, en un tópico que existe, es como el error 3: se intenta de nuevo por hasta 60 segundos. Un tópico que está creciendo puede no mostrarla todavía.

**Un `offset` negativo sin error** detiene al cliente. Lo mismo vale para cualquier respuesta sobre algo que no se pidió.

**El puerto 0** se rechaza en la configuración, antes de cualquier conexión, porque ningún servidor puede usarlo.

**El nombre del cliente** es siempre `tremor`. Es lo que aparece en los logs y en las cuotas de Kafka.

## Consecuencias

- Basta leer el error para saber dónde mirar: una conexión rechazada, una máquina en silencio, o un Kafka que todavía está arrancando.
- Hay un decodificador más, para una respuesta de 16 bytes.
- Un broker más antiguo se rechaza en la primera pregunta, y no más tarde por una conexión cerrada.
- `EADDRNOTAVAIL` y `ENFILE` pueden venir de otro programa con un defecto. El cliente entonces intenta para siempre, y cada intento se avisa.
- Lo que Linux hace con `SO_LINGER`, y que `close` libera el descriptor también cuando da un error, no tiene prueba formal.
