# 33. Un mensaje que no conocemos detiene al cliente

[English](0033-a-message-we-do-not-know-stops-the-client.md) · [Português (Brasil)](0033-a-message-we-do-not-know-stops-the-client.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Un servidor PostgreSQL tiene unos 25 tipos de mensaje. Este cliente solo envía comandos que traen de vuelta 10 de ellos. Los otros responden a lo que nunca pide: `COPY`, `LISTEN`, la descripción de una tabla, un comando sin texto. Cada mensaje dice su tamaño, así que el cliente podría saltarse uno que no conoce.

## Opciones

- **Saltarlo y seguir.** Funciona mientras el mensaje no signifique nada para nosotros. Si significa algo, nadie se entera de que llegó.
- **Leerlos todos,** también los que nada usa. Más reglas para escribir y demostrar, sin ninguna ganancia.
- **Detenerse.** Un mensaje que no pedimos dice que el cliente, o el servidor, no está donde el otro cree.

## Decisión

El codec lee los 10 tipos que este cliente puede recibir. Cualquier otro tipo es un error, con la letra del mensaje, y también es un error un mensaje con bytes después de su último campo. Después de un error del codec, el cliente cierra la conexión. PostgreSQL debería entonces deshacer la transacción que estaba abierta: es lo que dice su documentación, y el pull request 5 de esta fase lo pone a prueba con un servidor real.

## Consecuencias

- Un comando que trae otro tipo de mensaje, como `COPY`, no funciona hasta que el codec aprenda ese tipo.
- Un PostgreSQL futuro puede enviar un tipo nuevo sin que nadie lo pida. El cliente se detendría con un error claro, en vez de seguir sin saber. La versión 3.0 del protocolo, que es la que pedimos, no debería cambiar.
- Si el mensaje llega después de enviar `COMMIT` y antes de su respuesta, el cliente no sabe si se guardó: es el caso desconocido de la [decisión 28](0028-commit-goes-alone.es-419.md).
