# 52. Sin ningún broker y sin error, el cliente lo intenta de nuevo

[English](0052-no-broker-and-no-error.md) · [Português (Brasil)](0052-no-broker-and-no-error.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El cliente en Rattle se detiene si Metadata no tiene exactamente un broker ([decisión 22](0022-where-the-client-connects-and-starts.es-419.md)). Esa regla era sobre clústeres con más de uno, y también alcanzaba a una lista vacía. Un Kafka que se está deteniendo da el error 5 con esa lista, y los errores van primero, así que el cliente lo intenta de nuevo. Pero, sin ningún error, se detenía del todo, y alguien tenía que iniciarlo otra vez.

Un broker falso lo mostró. El código de Kafka 4.4.0 dice cómo uno de verdad podría hacer lo mismo. Para responder a Metadata, `KafkaApis.scala` lee primero el tópico y después la lista de `brokers`. Cada uno lee el estado del clúster en su propio momento, en `KRaftMetadataCache.java`. Si el broker se marca como no disponible entre los dos, el tópico viene sin error y con un líder, y la lista viene vacía.

**Eso se leyó, y no se vio ocurrir.** Un Kafka de verdad se congeló por 20 segundos con `docker pause`, 8 veces. Su propio log dice que se marcó como no disponible en todas, y como disponible de nuevo en el mismo milisegundo. Eso no ocurre siempre: en otras máquinas, un Kafka congelado por el mismo tiempo a veces ni se marcó. Ninguna de las 32.000 respuestas que esperaban su vuelta tenía la lista vacía. Y ninguna de las 80 caídas del [diario de la Fase 5](../journal/phase-5.es-419.md) detuvo al cliente.

En el código que se leyó, un líder -1 viene siempre con un error. Así que la respuesta del broker falso, con -1 y sin error, no es una que ese código da.

## Opciones

- **Detenerse**, como antes: la regla es simple, pero una caída que pasa sola deja al cliente detenido.
- **Intentarlo por 60 segundos y detenerse**, como con un tópico que no existe.
- **Intentarlo de nuevo para siempre**, como con el error 5.

## Decisión

- Sin error en el tópico y en la partición, y sin ningún broker en la lista, el cliente lo intenta de nuevo para siempre. Las esperas son las del error 5, desde el mismo offset ([decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md)).
- El líder que venga en esa respuesta no importa.
- Cada intento es un evento, con el motivo: `Brokers`, y una cuenta de 0.
- Los códigos de error siguen yendo primero.
- El cliente se sigue deteniendo con más de un broker, y con un líder que no es el único broker.

## Consecuencias

- La prueba formal estaba bien, y la regla no: el cliente hizo exactamente lo que decía la especificación, y la especificación no preveía este caso.
- Tres leyes en `rattle/tremor_kafka/client/lemmas/LoopLaws.antt` lo dicen para cualquier número: ningún broker lo intenta de nuevo, cualquier otro número se detiene, y cualquier otro líder también.
- Un broker que siempre da una lista vacía se intenta para siempre, una vez cada 5 segundos, y cada intento se avisa. Quien ejecuta el cliente tiene que mirar los eventos.
- Los consumers en Python y en Go usan otras bibliotecas. Esta decisión no es sobre ellos.
