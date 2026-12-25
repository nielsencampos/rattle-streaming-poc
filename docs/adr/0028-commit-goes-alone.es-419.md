# 28. El COMMIT va solo, después de todas las respuestas

[English](0028-commit-goes-alone.md) · [Português (Brasil)](0028-commit-goes-alone.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 5](0005-the-offset-lives-with-the-data.es-419.md) pone los eventos y el offset en una sola transacción, y promete que el `COMMIT` nunca se envía antes de la actualización del offset. Un PostgreSQL 19 real mostró que el orden no alcanza:

| Qué pasa | Qué responde PostgreSQL |
|---|---|
| La actualización del offset encuentra otro número allí | `UPDATE 0`, que no es un error |
| `COMMIT` después de un error en la transacción | `ROLLBACK`, sin error |
| `COMMIT` sin transacción abierta | `COMMIT`, con un aviso |

Si el `COMMIT` va junto con el resto, la primera línea guarda los eventos sin su offset.

## Opciones

- **Todo en un viaje.** Es lo más rápido, y guarda el primer caso de la tabla.
- **Un SQL que falla cuando ninguna fila cambia.** Un solo viaje, pero la regla se esconde dentro de cada comando, y quien escribe el SQL tiene que acordarse de ella.
- **El `COMMIT` en un segundo viaje.** Un viaje más por lote.
- **Quién escribe `BEGIN` y `COMMIT`:** el programa que usa la biblioteca, o la biblioteca.

## Decisión

La biblioteca escribe `BEGIN` y `COMMIT`, y nadie más. El programa entrega sus comandos y dice, para cada uno, cuántas filas tiene que cambiar, o que cualquier número sirve. El offset pide exactamente 1.

El `COMMIT` va solo, únicamente después de que llegaron todas las respuestas, sin error, con el número de filas que cada comando pidió y con la transacción abierta.

**El final es uno de tres:**

| Final | Cuándo |
|---|---|
| Guardado | La transacción estaba abierta, y la respuesta al `COMMIT` fue `COMMIT` |
| No guardado | Algo falló antes de enviar el `COMMIT`, o la respuesta a él fue un error o `ROLLBACK` |
| No se sabe | El `COMMIT` pudo haber salido, y la conexión se cayó antes de la respuesta |

Después de enviar el `COMMIT`, la [decisión 34](0034-only-our-commit-ends-the-transaction.es-419.md) dice qué errores significan "no guardado" y cuáles significan "no se sabe".

Cuando no se guarda por un error o por el número de filas, el cliente cierra la conexión, y PostgreSQL deshace la transacción.

## Consecuencias

- Esto hace más fuerte la promesa de la decisión 5: el `COMMIT` espera las respuestas, y no solo su turno.
- "No se sabe" no es un error para esconder. El consumer de la Fase 5 lee otra vez el offset en la base de datos, como dice el [plan](../plan.es-419.md). Eso solo no basta, y la [decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md) dice qué protege los datos.
- Un viaje más tarda menos de 1 ms en esta máquina.
- Una falla cuesta una conexión nueva. Con un lote a la vez, eso es más barato que un estado más para probar.
- Por probar: cuándo se envía el `COMMIT`, y cuándo la biblioteca dice "guardado". Se supone: que PostgreSQL conserva lo que confirmó, y deshace la transacción de una conexión cerrada. Los tests van a mostrar los dos.
