# 19. Checkpoints que el propio Kafka espera

[English](0019-checkpoints-that-kafka-waits-for.md) · [Português (Brasil)](0019-checkpoints-that-kafka-waits-for.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Guardar en cada record es lento, y guardar solo por tamaño puede esperar para siempre. El plan pide lo que llegue primero, un tiempo o un tamaño. Fetch tiene los dos, `max_wait_ms` y `min_bytes`, pero tienen una trampa: Kafka solo cuenta los bytes de una partición hasta su límite, `partition_max_bytes`. Si `min_bytes` es mayor, el tamaño nunca se alcanza.

Un Kafka 4.4.0 real lo mostró, con 1,5 MB listos para leer y 3 segundos de espera máxima:

| `min_bytes` | `partition_max_bytes` | Tiempo hasta responder |
|---|---|---|
| 1 MiB | 1 MiB | 14 ms |
| 1 MiB y 1 byte | 1 MiB | 3.007 ms |
| 1 MiB | 2 MiB | 4 ms |

## Opciones

- **Juntar en el cliente**, con un reloj y un buffer propios.
- **Dejar que Kafka junte**, con límites que no se contradigan.

## Decisión

Kafka junta. Quien usa elige los valores. El cliente no tiene ninguno por omisión: los pide todos, y rechaza los que se contradicen. Estos son los que recomendamos, y que el consumer de la Fase 5 va a pasar:

- `max_wait_ms`: 5.000.
- `min_bytes`: 1 MiB, que son 1.048.576 bytes.
- `partition_max_bytes` y `max_bytes`: 4 MiB.

El cliente rechaza, antes de conectar, un `min_bytes` mayor que `partition_max_bytes` o que `max_bytes`.

## Consecuencias

- El cliente no necesita un buffer propio entre las respuestas.
- 1 MiB es cuándo responde Kafka, no el tamaño de lo que se guarda, que puede tener hasta 4 MiB, o más, si el primer batch solo es mayor.
- Kafka puede responder antes con menos, por ejemplo al final de un segmento viejo del log. Guardar menos no hace daño.
- Los 5 segundos cuentan desde cada pedido, así que el tiempo de la función se suma a ellos.
