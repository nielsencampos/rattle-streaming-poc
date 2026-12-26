# 55. El cliente pide no leer tablas enteras, al entrar

[English](0055-the-client-asks-not-to-read-whole-tables.md) · [Português (Brasil)](0055-the-client-asks-not-to-read-whole-tables.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los consumers en Python y Go desactivan `enable_seqscan` en su sesión, para que PostgreSQL busque las filas de cada evento por un índice, incluso después de hacer un plan con la tabla vacía (decisiones [48](0048-how-python-sees-time-and-errors.es-419.md) y [51](0051-how-go-sees-postgresql.es-419.md)). El cliente en Rattle no podía hacerlo: rechaza `SET` ([decisión 34](0034-only-our-commit-ends-the-transaction.es-419.md)), y su primer mensaje solo tenía el usuario, la base de datos, el nombre del programa y la codificación.

## Opciones

- **Aceptar `SET` entre los comandos.** Abriría la puerta a `SET ROLE` y a otros, por una sola configuración.
- **En el usuario de la base de datos, con `ALTER ROLE`.** Los consumers dependerían de algo que no está en su código.
- **Cualquier configuración en el primer mensaje.** Quien llama también podría cambiar quién entra, porque `user` es un nombre de la misma lista. Hay más que probar, y solo hace falta una configuración.
- **Solo esta configuración, en el primer mensaje.**

## Decisión

`Who` tiene un campo más, `whole_tables`. Con `false`, el primer mensaje tiene `options` con `-c enable_seqscan=off`, byte por byte como lo envía libpq. Con `true`, el mensaje es el de antes. El consumer va a usar `false`.

## Consecuencias

- Probado: el primer mensaje tiene la opción cuando se pide, y solo entonces, y nada más cambia en él. No probado: que PostgreSQL obedece. Una prueba le pregunta a un PostgreSQL 19 de verdad, en la misma sesión, antes y después de una transacción.
- La configuración empieza con la sesión, así que ningún comando se ejecuta sin ella, y termina con ella.
- Es una preferencia: sin un índice que sirva, PostgreSQL todavía lee la tabla entera. La prueba que cuenta las filas viene con el SQL del consumer.
- Otra configuración necesita otro campo, y un cambio en la especificación.
