# 41. El consumer reconoce el log donde se detuvo

[English](0041-the-consumer-recognizes-the-log.md) · [Português (Brasil)](0041-the-consumer-recognizes-the-log.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 22](0022-where-the-client-connects-and-starts.es-419.md) dejó un punto ciego. Si el tópico se crea otra vez, o Kafka pierde el final del log, y el log después crece más allá del offset guardado, el cliente sigue desde ahí y pierde `records`, sin ningún aviso. El offset vive en PostgreSQL, así que puede durar más que el Kafka del que vino.

Mientras el log es más corto que el offset, Kafka responde con el error 1 y el cliente se detiene. El problema es solo un log que creció.

## Opciones

- **Aceptarlo, y solo dejarlo escrito.** Se perderían `records` en silencio, y eso es lo que este proyecto no hace.
- **Pedirle a Kafka la identidad del tópico.** Necesita una versión más nueva de Metadata, con su codec y sus demostraciones. No vería un log que perdió el final, ya que el tópico es el mismo.
- **Leer otra vez el último record que se guardó**, y compararlo.

## Decisión

`consumer_offsets` también conserva el último record anterior al offset: su offset, su hora y su clave. Cambian en el mismo comando que `next_offset`.

Cuando el consumer empieza y hay un offset guardado, pide a Kafka desde ese último record, y no desde el siguiente. El primer record que llega tiene que tener el mismo offset, la misma hora y la misma clave. Si es así, el consumer lo deja afuera y sigue. Si no, se detiene con un error propio, y no guarda nada.

**La salida es a mano.** El tópico recibe otro nombre, en el producer y en el consumer, y el producer se inicia de nuevo, para enviar otra vez la última semana. El nombre nuevo no tiene offset, así que se lee desde el principio.

## Consecuencias

- Las versiones que llegan otra vez no cambian nada en las tablas, ya que cuenta la primera llegada.
- Con un nombre nuevo, los `records` rechazados de los dos logs no se mezclan. Con el mismo nombre, dos de ellos podrían tener el mismo offset, y el segundo daría el error `23505` y detendría al consumer.
- Solo mira cuando el consumer empieza. Si Kafka pierde el final del log con el consumer en marcha, y el log crece antes de que se conecte otra vez, nada lo muestra hasta el próximo inicio.
- Si el último record ya no está en el log, el consumer se detiene, aunque no se haya perdido nada. Nuestro tópico conserva todo y no tiene compactación, así que eso no pasa aquí.
- Dos `records` diferentes con el mismo offset, la misma hora y la misma clave no se distinguirían.
- El producer recuerda en memoria lo que Kafka confirmó. Después de que Kafka pierde `records`, hay que iniciarlo de nuevo.
- La [decisión 47](0047-a-row-that-is-already-there.es-419.md) cambia cómo se detiene en un rechazo que ya existe: con un error propio, y no con `23505`.
- El nombre del tópico es `TREMOR_TOPIC`, para el producer, los consumers y `create-topic` ([configuración](../consumer.es-419.md#configuración)).
