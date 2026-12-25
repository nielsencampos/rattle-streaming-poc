# 47. Una fila que ya existe lleva al consumer al offset

[English](0047-a-row-that-is-already-there.md) · [Português (Brasil)](0047-a-row-that-is-already-there.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 42](0042-after-not-known-read-the-offset.es-419.md) tiene un caso que pasa solo: el primer `COMMIT` todavía espera, la conexión nueva lee el offset viejo e intenta la misma parte otra vez. La decisión cuenta con que el comando del offset cambie 0 filas.

Pero ese comando es el último de la parte. Un PostgreSQL 19 real, con un `COMMIT` que esperaba a un servidor de respaldo que no existe, respondió esto al segundo intento, una vez para cada caso:

| Lo que tiene la parte | Un `INSERT` simple | Con `ON CONFLICT DO NOTHING` |
|---|---|---|
| Un record rechazado | Error `23505`, en `rejected_events` | 0 filas, y después 0 filas en el offset |
| El primer offset de todos | Error `23505`, en `consumer_offsets` | 0 filas |

Por la [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md), `23505` detiene al consumer. Por la [decisión 44](0044-when-docker-starts-it-again.es-419.md), Docker no lo inicia otra vez. Entonces un reinicio en un mal momento detendría el servicio, sin nada mal en los datos.

## Opciones

- **Poner `23505` entre los errores que pasan.** También escondería un defecto de verdad, que se intentaría sin fin.
- **El comando del offset primero.** Lo descubriría antes que los demás. Pero la regla que se va a demostrar en Rattle tiene el offset como último comando ([decisión 40](0040-a-large-response-is-saved-in-parts.es-419.md)).
- **`ON CONFLICT DO NOTHING`,** y contar las filas.

## Decisión

Los dos `INSERT`, el de un rechazo y el del primer offset, tienen `ON CONFLICT DO NOTHING`. El de `rejected_events` no dice en qué columnas: para decirlo, el usuario del consumer necesitaría leer la tabla, y solo puede escribir.

**0 filas, en un rechazo o en el offset, deshacen la parte.** La función entonces lee el offset en una conexión nueva, como en la decisión 42, y hace lo que dice su tabla, con una diferencia: si un rechazo ya existía y el offset todavía es el de antes de la parte, el consumer se detiene con un error.

Ese último caso no es un `COMMIT` que espera. PostgreSQL solo responde 0 filas después de que la otra transacción terminó, y el offset cambió con ella. Entonces el rechazo vino de otro log con el mismo nombre, o alguien cambió el offset a mano ([decisión 41](0041-the-consumer-recognizes-the-log.es-419.md)).

## Consecuencias

- Esto corrige la decisión 41, que contaba con el error `23505` para detener al consumer. Todavía se detiene, ahora con un error propio.
- Hay que leer el número de filas de cada rechazo, y no solo el del offset. Sin eso, un rechazo podría desaparecer en silencio.
- Vale para los tres consumers, ya que el SQL es el mismo.
- La tabla de arriba salió de programas desechables, solo con las dos tablas del caso. Las pruebas del consumer repiten los dos casos con las reales, y también el rechazo de otro log.
