# ¿Se puede confiar en el código que escribe una IA?

[English](home.md) · [Português (Brasil)](home.pt-BR.md) · **Español (Latinoamérica)**

Un laboratorio para averiguarlo, todavía en construcción: un flujo real de terremotos y programas que llevan una prueba formal de lo que hacen.

- [Leer el diario](../docs/journal/phase-0.es-419.md)
- [Por qué este proyecto](../docs/why.es-419.md)
- [Kafka en un disco de vinilo](../docs/kafka-on-vinyl.es-419.md), para quien nunca trabajó en TI

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

## El diario

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo tomó.

- [Fase 0](../docs/journal/phase-0.es-419.md): Rattle compilado desde el código en dos máquinas, en 3 h 42 min en un mini PC con un ventilador de mesa, y la primera prueba formal.
- [Fase 1](../docs/journal/phase-1.es-419.md): Kafka, PostgreSQL y el producer que lee los terremotos.

## Qué es

El USGS publica los terremotos de todo el mundo. Un producer, en Python, los lee y los envía a Kafka. El plan es que un consumer revise cada uno y lo guarde en PostgreSQL, y que ese consumer y sus clientes de Kafka y PostgreSQL estén escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable.

## En qué punto está

Las Fases 0 y 1 están listas. La Fase 2 es la siguiente, y el [plan](../docs/plan-1.0.es-419.md) las describe todas.

| Fase | Qué trae | Situación |
|---|---|---|
| 0 | Rattle compilado y el primer programa probado | Lista |
| 1 | Kafka, PostgreSQL, el mensaje y el producer | Lista |
| 2 a 4 | Clientes de Kafka y PostgreSQL, en Rattle | Sin empezar |
| 5 | Consumer de terremotos, en Rattle | Sin empezar |
| 6 | Servidor MCP, para preguntar sobre los terremotos | Sin empezar |
| 7 | Informe y revisión final | Solo este sitio |

## Qué está probado y qué no

**Con prueba formal:** un programa pequeño, [`rattle/here`](../rattle/here/src/main.rt), que abre una conexión TCP, envía un saludo y lee la respuesta.

- Hace como máximo cuatro llamadas al sistema, en orden, y nada más. Nunca entra en pánico.
- Si su código de salida es 0, la respuesta fue el mismo saludo.

**Con tests, pero sin prueba formal:** el producer, que está en Python. Su primera ejecución real publicó 1.812 terremotos en Kafka.

**Sin prueba formal:**

- Los clientes y el consumer. Todavía no existen, así que las tablas de PostgreSQL están vacías.
- El compilador. El que se compiló aquí viene sin una prueba sobre sí mismo, y confiamos en él.
- El mundo de afuera: la red, Kafka y PostgreSQL. Una prueba cubre lo que nuestro código hace con lo que ellos responden.

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](../docs/adr/0008-proofs-run-outside-github.es-419.md).

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está en [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), bajo la [licencia MIT](../LICENSE), y el [README](../README.es-419.md) dice cómo correrlo.
