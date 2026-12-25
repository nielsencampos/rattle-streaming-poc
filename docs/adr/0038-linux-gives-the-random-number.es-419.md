# 38. Linux da el número aleatorio de cada inicio de sesión

[English](0038-linux-gives-the-random-number.md) · [Português (Brasil)](0038-linux-gives-the-random-number.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Cada inicio de sesión con SCRAM empieza con un número aleatorio del cliente. La firma del servidor cubre ese número, así que una respuesta vieja del servidor, guardada por alguien, no sirve en un inicio de sesión nuevo. Un PostgreSQL 19 real no verifica ese número: aceptó uno vacío.

Las reglas del inicio de sesión son código puro, como dice la [decisión 1](0001-raw-system-calls-and-pure-codecs.es-419.md), y el código puro no puede hacer un número aleatorio.

## Opciones

- **El programa que usa la biblioteca da el número.** La biblioteca tiene una llamada al sistema menos, y cada programa puede equivocarse, como al usar siempre el mismo número.
- **El cliente se lo pide a Linux,** con `getrandom`. La biblioteca de Rattle tiene esa llamada, con un contrato.

## Decisión

El cliente le pide 18 bytes a Linux, tantos como usa `libpq`, y los escribe en Base64, lo que da 24 caracteres. Los pide antes de abrir la conexión. Si Linux da un error o menos bytes, el cliente se detiene con un error, y nunca sigue con un número propio.

Las reglas del inicio de sesión reciben el número desde afuera. Así los tests pueden dar el del ejemplo público.

## Consecuencias

- Por demostrar: que el número en el mensaje es el que dio Linux.
- Se supone: que nadie puede adivinarlo. Ningún contrato dice eso.
- Un inicio de sesión sin contraseña no pide ningún número.
