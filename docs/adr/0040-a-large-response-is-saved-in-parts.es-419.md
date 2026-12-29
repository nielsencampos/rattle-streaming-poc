# 40. Una respuesta grande se guarda en partes

[English](0040-a-large-response-is-saved-in-parts.md) · [Português (Brasil)](0040-a-large-response-is-saved-in-parts.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

`save` no escucha señales, así que su límite de tiempo tiene que quedar por debajo de los 10 segundos de `docker stop` ([decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md)). Una respuesta de Kafka puede tener 4 MiB ([decisión 19](0019-checkpoints-that-kafka-waits-for.es-419.md)), que son unos 30.000 eventos, según nuestra estimación.

En un contenedor con 4 núcleos, un cliente en Python guardó eventos en un PostgreSQL 19 real, con tres comandos para cada uno y una sola transacción. Se ejecutó una vez:

| Eventos | Tiempo |
|---|---|
| 250 | 0,11 s |
| 2.500 | 0,86 s |
| 10.000 | 10,02 s |

Una parte de eso era un índice que faltaba ([decisión 43](0043-an-old-id-points-to-the-current-one.es-419.md)). Pero cualquier límite de tiempo tiene un lote que no cabe en él. Ese lote agotaría el tiempo, se intentaría entero otra vez, y nunca se guardaría.

## Opciones

- **Pedir menos a Kafka.** Simple, pero un primer lote más grande viene entero de todos modos.
- **Un límite mayor**, y un tiempo mayor para `docker stop`. Solo cambia el problema de lugar.
- **Guardar la respuesta en partes.**

## Decisión

La función guarda los `records` en orden, en transacciones de 1.000 `records` como máximo. Cada una tiene sus eventos, sus rechazos y el offset que sigue a ellos, y pide el offset que dejó la anterior.

Entre dos partes, la función mira la señal, sin esperar. Si llegó una, responde `TryAgain`, con `saved_to` en el primer record que no está guardado, y el cliente sale enseguida ([decisión 26](0026-the-loop-tries-again-tells-and-ends.es-419.md)). Da la misma respuesta si una parte falla con un error que pasa, y así lo que ya se guardó no se hace de nuevo.

Cada `save` tiene un límite de 8 segundos. Con el segundo de la despedida, todavía queda por debajo de 10.

## Consecuencias

- Con el índice, 1.000 eventos tardaron de 0,21 a 0,26 s en el mismo contenedor. El programa en Rattle se midió después, en el [diario de la Fase 5](../journal/phase-5.es-419.md).
- Una respuesta deja de ser todo o nada. Cada parte sí lo es, y eso es lo que pide la [decisión 5](0005-the-offset-lives-with-the-data.es-419.md).
- Más transacciones cuestan más escrituras en el disco. Con unos 250 eventos por día, eso no cambia nada. La comparación de la Fase 7 usa el mismo límite de 1.000 registros por parte en los tres consumers.
- Por demostrar: que cada record de una parte está en sus comandos, guardado o rechazado, y que el último comando es el offset, con exactamente 1 fila.
- La [decisión 59](0059-the-eight-seconds-are-of-the-whole-try.es-419.md) corrige el límite: los 8 segundos son de todo el intento, con la conexión nueva y la lectura del offset, y no solo de `save`.
