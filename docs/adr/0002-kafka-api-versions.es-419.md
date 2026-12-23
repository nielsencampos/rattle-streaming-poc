# 2. Una API flexible de Kafka y tres simples

[English](0002-kafka-api-versions.md) · [Português (Brasil)](0002-kafka-api-versions.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Kafka 4.4.0 acepta ApiVersions de 0 a 5, Metadata de 0 a 13, ListOffsets de 1 a 11 y Fetch de 4 a 18. Las versiones más nuevas son "flexibles": tienen longitudes compactas y tagged fields, así que hay más que probar.

## Opciones

- **La menor de cada una: 0, 0, 1 y 4.** El mínimo de código. Nunca se leería un tagged field.
- **La mayor de cada una.** IDs de tópico, sesiones de fetch y épocas del líder, que un consumer de una sola partición no necesita.
- **La menor que ayuda: 3, 4, 1 y 4.**

## Decisión

ApiVersions v3, Metadata v4, ListOffsets v1 y Fetch v4. ApiVersions v3 es flexible, así que las pruebas sobre tagged fields sirven a un mensaje real. Metadata v4 permite al cliente decir que un tópico inexistente no se debe crear. Las otras dos son las menores que el broker acepta.

## Consecuencias

- El encabezado de la respuesta de ApiVersions es siempre de la versión 0, aunque el cuerpo sea flexible. Es un caso especial en el código.
- Un tagged field desconocido se omite, nunca es un error.
- El cliente revisa los rangos que el broker anuncia y se detiene con un mensaje claro si falta uno de los nuestros.
- Un Kafka futuro puede eliminar estas versiones, como hizo la 4.0 con otras más antiguas.
