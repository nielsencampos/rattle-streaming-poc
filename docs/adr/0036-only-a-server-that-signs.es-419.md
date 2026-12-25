# 36. Con contraseña, solo un servidor que firma

[English](0036-only-a-server-that-signs.md) · [Português (Brasil)](0036-only-a-server-that-signs.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

En SCRAM, el cliente demuestra que sabe la contraseña sin enviarla, y el servidor responde con una firma que solo puede hacer quien sabe la contraseña. La [decisión 3](0003-scram-written-in-rattle.es-419.md) dice que el cliente la verifica.

Pero un servidor falso puede omitir la firma. Pusimos a prueba `libpq`, la biblioteca en C del propio PostgreSQL, con su configuración predeterminada. Rechaza una firma equivocada, y entra en un servidor que dice "ya entraste" sin ninguna. Si el servidor pide la contraseña abierta, la envía.

Un PostgreSQL 19 real da el mismo error, `28P01`, para una contraseña equivocada, un usuario que no existe, un usuario sin contraseña y una contraseña vencida. Solo el log del servidor dice cuál fue.

## Opciones

Para el servidor que no firma:

- **Entrar,** como `libpq`.
- **Rechazarlo.**

Para un servidor que no pide contraseña:

- **El cliente siempre tiene una contraseña.** Una sola forma de entrar, y los tests de la Fase 4a tienen que cambiar.
- **La contraseña es opcional.**

Para una contraseña equivocada:

- **Un error nuestro.**
- **El error de PostgreSQL,** que el cliente ya da.

## Decisión

**Con contraseña, el cliente solo entra después de una firma correcta.** Un servidor que no pide nada, pide otro tipo de contraseña o se salta la firma es rechazado.

**La contraseña es opcional.** Sin ella, todo queda como en la Fase 4a: el cliente solo entra en un servidor que no pide nada.

**Una contraseña equivocada es el error de PostgreSQL,** con `28P01`. Por la [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md) no pasa, así que nadie intenta de nuevo.

Una contraseña vacía, o con algo fuera del ASCII imprimible, se rechaza antes de que se abra la conexión.

## Consecuencias

- El cliente es más estricto que `libpq`. Un servidor configurado con `trust` es rechazado si el programa da una contraseña.
- El consumer de la Fase 5 siempre exige una contraseña. Si falta o está vacía en la configuración, el consumer se detiene con un error claro antes de abrir una conexión, y nunca intenta entrar sin ella.
- El error no puede decir si lo equivocado es la contraseña o el usuario. El log del servidor sí puede.
- Por demostrar: que un cliente con contraseña nunca dice que entró sin una firma correcta, para cualquier mensaje que llegue. Se supone: que nadie hace esa firma sin saber la contraseña, o lo que PostgreSQL guarda de ella.
- Una firma correcta muestra que respondió alguien que sabe la contraseña, y no que sea el servidor al que se conectó el cliente. Alguien en el medio puede pasar los mensajes al servidor verdadero, y las dos firmas salen correctas. Sin TLS, por la [decisión 3](0003-scram-written-in-rattle.es-419.md), el cliente no puede notarlo. Nuestras conexiones quedan dentro de la misma computadora.
- Los tests tienen el ejemplo público de la RFC 7677, y un intercambio con un servidor real. Ese pone en Git la prueba de una contraseña, así que la contraseña es inventada, y dice que es un ejemplo.
- Lo que hace `libpq` aquí no es un descubrimiento nuestro. Un comentario en su propio código, en `fe-auth.c` de la versión 17.10, dice que acepta un servidor que omite la firma, que siempre fue así, y que tal vez sea un punto para revisar. Quien usa `libpq` puede exigir la firma con `require_auth=scram-sha-256`: con eso, `libpq` 18 rechazó a nuestro servidor falso.
