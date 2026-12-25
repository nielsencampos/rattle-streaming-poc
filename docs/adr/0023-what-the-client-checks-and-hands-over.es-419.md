# 23. Lo que el cliente verifica en los `records`, y lo que entrega

[English](0023-what-the-client-checks-and-hands-over.md) · [Português (Brasil)](0023-what-the-client-checks-and-hands-over.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El codec da todos los batches y todos los `records` que llegaron ([decisión 16](0016-the-codec-reads-all-the-client-chooses.es-419.md)), y el cliente elige. La Fase 5 también necesita la hora de cada record, para saber cuándo entró en Kafka cada versión de un evento. Había tres preguntas abiertas: qué hora, qué hacer con números sin sentido, y cuánto cuesta un defecto.

Un offset repetido no es solo teoría. En un batch v2 sin compresión, el `LogValidator` de Kafka (`assignOffsetsNonCompressed` y `validateBatch`) verifica la cuenta en el encabezado del batch, pero no el `offset_delta` de cada record. Así que, según la lectura del código, un producer con un bug puede mandar todos los `records` con la diferencia 0, y el broker lo acepta. El consumidor del propio Kafka, `CompletedFetch`, entregaría el primero y saltaría los otros sin decir nada. Un Kafka 4.4.0 real aceptó un batch así, en el pull request 6.

## Opciones

- **Un record repetido o fuera de orden:** saltarlo, como el consumidor de Kafka; o detenerse.
- **Una suma que no cabe en 64 bits:** dejar que dé la vuelta, como en Java; usar el número más cercano; o detenerse.
- **Un record sin hora:** rechazarlo; entregar -1; o decir que no hay ninguna.
- **Después de un defecto:** entregar los `records` buenos que vinieron antes; o ninguno de la respuesta.

## Decisión

**Lo que sale:** todo record desde el offset pedido en adelante, en orden, salvo los de los batches de control, cada uno con offset, hora, clave, valor y encabezados. El próximo offset es el que viene después del último batch, aunque sea de control o no tenga ningún record. Una respuesta sin ningún batch y sin ningún byte cortado es normal: ningún record, y el mismo offset otra vez.

**La hora**, en milisegundos: si es la del log, la mayor del batch; si no lo es, la primera del batch más la diferencia del record. Kafka escribe -1 para "sin hora", y el cliente dice que no hay ninguna. Cualquier otro número sale como vino, incluso uno negativo.

**Lo que detiene al cliente**, cada caso con su error, que dice el offset:

| Error | Cuándo |
|---|---|
| `BatchOrder` | un batch empieza antes del final del anterior, o por debajo de 0 |
| `BatchEnd` | un batch termina antes de su comienzo |
| `NextOffset` | el offset después de un batch no cabe en 64 bits |
| `RecordOffset` | el offset de un record no cabe en 64 bits |
| `RecordOrder` | un record está repetido, fuera de orden o fuera de su batch |
| `Time` | la hora de un record no cabe en 64 bits |
| `OnlyCut` | solo vino el comienzo de un batch |
| `Behind` | todos los batches terminan antes del offset pedido |

**Dónde mira:** un record anterior al offset pedido también se verifica, salvo su hora, que nadie recibe. De un batch de control solo se verifican el comienzo y el final, y no lo que está adentro.

**Un defecto, ningún record.** Los `records` buenos que vinieron antes, en la misma respuesta, tampoco se entregan. Nada se pierde, porque el offset no avanza.

**La configuración:** un `max_wait_ms` o un `min_bytes` por debajo de 1 también se rechaza, porque el cliente le preguntaría a un tópico vacío una y otra vez sin pausa.

## Consecuencias

- Un batch malo en el log detiene al cliente siempre en el mismo lugar, hasta que alguien mire. El error dice dónde. El consumidor de Kafka seguiría adelante, con `records` que faltan.
- Tres `records` con la diferencia 0 se mandaron a un Kafka real. `kafka-dump-log.sh`, que lee el archivo del broker, muestra los tres en el offset 0. Este cliente se detiene, y no entrega ninguno. El consumidor en Java entrega el primero, y salta dos sin decir nada. `librdkafka` entrega los tres.
- El costo de detenerse es que un batch así retiene la partición entera, y una nueva ejecución se detiene en el mismo lugar. La salida es a mano: mirar el batch con `kafka-dump-log.sh`, decidir qué hacer con sus `records`, y empezar el cliente desde el offset siguiente. En el test fue el offset 3, y siguió.
- Si el decodificador rechaza un batch, como uno comprimido, el offset en el error es el que se pidió, y puede haber batches buenos entre él y el malo.
- Los `records` buenos anteriores a un defecto también esperan, hasta una respuesta entera de ellos.
- En el plan, `published_at` no puede ser nulo, y un record puede venir sin hora. Nuestro producer siempre manda una. La [decisión 39](0039-what-is-refused-and-what-stops.es-419.md) rechaza el otro caso.
- Está probado formalmente que `choose` da exactamente esto, para cualquier respuesta, que los `records` salen en orden, que no falta ninguno de los pedidos, y que el próximo offset avanza si vino algún batch. Que el broker mandó todo lo que tiene es una suposición.
