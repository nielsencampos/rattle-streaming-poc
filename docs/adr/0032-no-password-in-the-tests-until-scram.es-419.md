# 32. Sin contraseña en los tests, hasta SCRAM

[English](0032-no-password-in-the-tests-until-scram.md) · [Português (Brasil)](0032-no-password-in-the-tests-until-scram.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La Fase 4a hace el codec y la sesión, y la Fase 4b hace el inicio de sesión con contraseña. Nuestro PostgreSQL pide una contraseña con SCRAM en cada conexión, así que hasta la 4b el cliente no puede entrar en él.

## Opciones

- **Probar solo con un servidor falso hasta la 4b.** La Fase 3 mostró lo que uno real encuentra y uno falso no.
- **Quitar la contraseña de nuestro Compose por algunas semanas.** Fácil de olvidar allí.
- **Un contenedor solo de los tests,** que no pide contraseña.

## Decisión

Los tests de la Fase 4a levantan un PostgreSQL propio, con la misma imagen, que acepta a cualquier usuario sin contraseña (`trust`). Su puerto se abre solo en 127.0.0.1, no tiene datos de nadie y se elimina al final. Nuestro Compose no cambia.

Hasta la 4b, el cliente solo acepta un servidor que no pide nada. Si el servidor pide cualquier tipo de contraseña, el cliente se detiene, y el error dice qué tipo.

## Consecuencias

- Lo que muestre la 4a todavía no vale para un servidor con contraseña. Los tests de la 4b corren los mismos casos de nuevo, con SCRAM.
- Mientras corren los tests, cualquier programa de esta computadora puede entrar en ese contenedor.
- El cliente nunca envía una contraseña sin protección, aunque el servidor la pida.
