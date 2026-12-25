# 3. SCRAM-SHA-256, escrito en Rattle

[English](0003-scram-written-in-rattle.md) · [Português (Brasil)](0003-scram-written-in-rattle.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

PostgreSQL pide SCRAM-SHA-256 de forma predeterminada. Eso exige SHA-256, HMAC, PBKDF2 y Base64, y la biblioteca de Rattle no tiene ninguno listo para nosotros.

## Opciones

- **`trust` en el contenedor.** Ningún trabajo y ninguna autenticación: quien llega al puerto entra.
- **Una biblioteca en C.** Su contrato sería un axioma. Consulta el [0001](0001-raw-system-calls-and-pure-codecs.es-419.md).
- **La nuestra, en Rattle.**

## Decisión

La nuestra, en una fase propia (4b), después del resto del cliente PostgreSQL. Cada función se prueba igual a una especificación corta que sigue su estándar y también se verifica con los vectores oficiales. El repositorio de Rattle ya especifica las rondas de SHA-256, bajo Apache-2.0: si lo copiamos, el aviso de licencia viene con él.

## Consecuencias

- La prueba dice que calculamos SHA-256. No dice que SHA-256 sea seguro.
- No se afirma nada sobre el tiempo de ejecución. Este código no es para una red hostil.
- Las contraseñas se limitan a ASCII imprimible, donde el paso SASLprep no cambia nada. Cualquier otra contraseña se rechaza con un mensaje claro.
- El cliente también verifica la firma del servidor, así que un servidor que no conoce la contraseña es rechazado.
- No hay TLS en la versión final, así que no hay channel binding.
