# 5. El offset vive junto a los datos

[English](0005-the-offset-lives-with-the-data.md) · [Português (Brasil)](0005-the-offset-lives-with-the-data.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer puede morir en cualquier momento. Ningún terremoto se puede perder, y ninguno se puede guardar dos veces.

## Opciones

- **Confirmar el offset en Kafka.** La forma habitual. El offset y los datos quedan en dos lugares, y una caída entre las dos escrituras deja uno distinto del otro.
- **Transacciones de Kafka.** Cubren lo que va de Kafka a Kafka, no lo que entra en PostgreSQL.
- **Guardar el offset en PostgreSQL.** Una sola transacción tiene los eventos, los rechazados y el offset.

## Decisión

El offset es una fila en `consumer_offsets` y avanza en la misma transacción que los eventos. El update exige el offset desde el que partió este consumer. Si no cambia ninguna fila, otro consumer llegó antes, y todo se deshace. La [decisión 42](0042-after-not-known-read-the-offset.es-419.md) completa esto: también puede ser un `COMMIT` de este mismo consumer cuya respuesta se perdió, así que el consumer lee el offset otra vez antes de decidir.

## Consecuencias

- Después de una caída, el consumer lee el offset de la base de datos y continúa. Si se perdió la respuesta de un COMMIT, la base de datos todavía sabe si ocurrió.
- Dos consumers por error desperdician trabajo, pero no dañan los datos.
- Las herramientas de Kafka no muestran el atraso del consumer. La base de datos sí.
- Probado: la sesión nunca envía COMMIT antes del update del offset. Supuesto: PostgreSQL cumple lo que promete sobre las transacciones. Una prueba mata al consumer en medio de un lote.
