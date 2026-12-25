# 30. Qué errores de PostgreSQL pasan solos

[English](0030-which-errors-of-postgresql-pass.md) · [Português (Brasil)](0030-which-errors-of-postgresql-pass.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

PostgreSQL le da a cada error un código de 5 caracteres, el SQLSTATE. Los dos primeros son su clase. Algunos errores pasan si el programa espera, y otros vuelven para siempre. Quien usa la biblioteca tiene que saber cuál es cuál.

## Opciones

- **Intentar todo de nuevo.** Una contraseña equivocada o un SQL roto se intentarían para siempre, en silencio.
- **Nunca intentar de nuevo.** Cada reinicio de PostgreSQL detendría al consumer.
- **Una lista de los errores que pasan.** Cualquier otro detiene.

## Decisión

Una lista. Una conexión perdida sigue la [decisión 24](0024-how-the-bytes-of-a-message-move.es-419.md), como en el cliente de Kafka. Un error de PostgreSQL pasa si está aquí:

| SQLSTATE | Qué es |
|---|---|
| `57P01`, `57P02`, `57P03` | El servidor se está deteniendo, se cayó o está iniciando |
| `53` | La clase de los recursos que faltan, como demasiadas conexiones o un disco lleno |
| `40` | La clase de una transacción que perdió contra otra, como en un deadlock |
| `55P03`, `57014`, `25P03` | Un bloqueo o un comando que tardó demasiado, o una transacción que quedó quieta |
| Cualquier otro | Detiene: contraseña, base de datos que no existe, SQL, permiso, dato que PostgreSQL rechaza o error de protocolo |

La biblioteca dice de qué tipo fue, con el código y el mensaje de PostgreSQL. No intenta de nuevo por su cuenta: la función del consumer responde `TryAgain`, y el cliente de Kafka ya espera cada vez más.

## Consecuencias

- El servidor real mostró `57P01`, `57P03`, `53300`, `57014` y `25P03` y, entre los que detienen, `22021`, `22P03`, `23502`, `28000`, `3D000`, `42P01` y `08P01`. Los otros de la lista vienen de su documentación.
- Un disco lleno se intenta de nuevo hasta que alguien libere espacio. Cada intento se informa.
- Un tipo nuevo de error detiene a un consumer sano. Es a propósito: se ve, y la lista puede crecer.
- El mensaje de PostgreSQL puede tener valores de la fila. Aquí son datos públicos.
