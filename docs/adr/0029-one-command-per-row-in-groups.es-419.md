# 29. Un comando por fila, enviados en grupos

[English](0029-one-command-per-row-in-groups.md) · [Português (Brasil)](0029-one-command-per-row-in-groups.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Un lote tiene muchas filas. El tiempo para guardarlo, en un PostgreSQL 19 real, en el Docker de esta máquina, la mediana de 5 ejecuciones, con un cliente en Python:

| Filas | Un viaje por fila | Todo enviado junto | Un comando, con arrays |
|---|---|---|---|
| 1 | 1,1 ms | 0,7 ms | 0,8 ms |
| 250 | 27,1 ms | 8,8 ms | 5,8 ms |
| 2.500 | 282,3 ms | 84,4 ms | 53,8 ms |

Enviar todo junto tiene una trampa. Si nadie lee las respuestas, estas llenan la memoria de la conexión, PostgreSQL deja de leer, y los dos lados esperan para siempre. Pasó después de 194.000 filas.

## Opciones

- **Un viaje por fila.** Simple, y el más lento.
- **Un comando con arrays,** de `unnest`. Lo más rápido. Pero si el lote tiene el mismo terremoto dos veces, lo que es normal aquí, PostgreSQL lo rechaza con el error `21000`.
- **Un comando por fila, todos juntos.** El mismo terremoto dos veces funciona, en orden. Necesita un límite.
- **Enviar y leer al mismo tiempo.** Sin límite, y lo más difícil de probar.

## Decisión

Un comando por fila, en grupos de 1.000 como máximo. Después de cada grupo viene un `Sync`, y el cliente lee todas sus respuestas antes de enviar el siguiente. Los grupos están en la misma transacción. Si uno falla, el siguiente no se envía.

Las respuestas a 1.000 filas tienen unos 21.000 bytes, lejos de lo que guarda una conexión.

## Consecuencias

- El consumer no tiene que buscar eventos repetidos en un lote.
- Es más lento que los arrays, unos 30 ms en 2.500 filas. Kafka trae unos 250 eventos por día.
- Una tabla con un trigger que manda un aviso largo por fila todavía podría llenar la conexión. Las nuestras no lo tienen, y el límite de tiempo terminaría la espera.
- Por probar: que ningún grupo pasa del límite, y que el siguiente espera las respuestas.
