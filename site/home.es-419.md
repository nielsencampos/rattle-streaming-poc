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
- [Fase 2](../docs/journal/phase-2.es-419.md): los mensajes de Kafka, con prueba formal en Rattle y tests con un broker real, y los dos puntos ciegos de las pruebas formales que encontró la revisión.
- [Fase 3](../docs/journal/phase-3.es-419.md): el cliente de Kafka, en curso. Empieza por lo que hace un Kafka real cuando se detiene y vuelve.

## Qué es

El USGS publica los terremotos de todo el mundo. Un producer, en Python, los lee y los envía a Kafka. El plan es que un consumer revise cada uno y lo guarde en PostgreSQL, y que ese consumer y sus clientes de Kafka y PostgreSQL estén escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable.

## En qué punto está

Las Fases 0, 1 y 2 están listas. La Fase 3, el cliente de Kafka, está en curso, y el [plan](../docs/plan-1.0.es-419.md) las describe todas.

| Fase | Qué trae | Situación |
|---|---|---|
| 0 | Rattle compilado y el primer programa probado | Lista |
| 1 | Kafka, PostgreSQL, el mensaje y el producer | Lista |
| 2 | Los mensajes de Kafka, en Rattle | Lista |
| 3 | Cliente de Kafka, en Rattle | En curso |
| 4 | Cliente de PostgreSQL, en Rattle | Sin empezar |
| 5 | Consumer de terremotos, en Rattle | Sin empezar |
| 6 | Servidor MCP, para preguntar sobre los terremotos | Sin empezar |
| 7 | Informe y revisión final | Solo este sitio |

## Qué está probado y qué no

**Con prueba formal:** un programa pequeño, [`rattle/here`](../rattle/here/src/main.rt), que abre una conexión TCP, envía un saludo y lee la respuesta.

- Hace como máximo cuatro llamadas al sistema, en orden, y nada más. Nunca entra en pánico.
- Si su código de salida es 0, la respuesta fue el mismo saludo.

**Con prueba formal:** los mensajes de Kafka que va a usar el cliente, en [`rattle/tremor_kafka`](../rattle/tremor_kafka): ApiVersions v3, Metadata v4, ListOffsets v1 y Fetch v4, con los record batches v2 y su CRC32C.

- Decodificar da exactamente lo que da la especificación, para cualesquiera bytes, con un error que dice qué campo, en qué byte. Nunca entra en pánico ni lee más allá del fin.
- Una cuenta mayor que los bytes que quedan se rechaza, y un batch con el CRC32C equivocado siempre se rechaza.
- Decodificar lo que se codificó devuelve el mismo valor.

**Con tests, pero sin prueba formal:**

- El producer, que está en Python. Su primera ejecución real publicó 1.812 terremotos en Kafka.
- Que un decodificador mantiene la misma pila y no reserva memoria antes de sus revisiones, con cuantos elementos sean. Tests con un millón de elementos lo muestran, y el código usa bucles, sin recursión.
- Qué quieren decir los valores de Kafka, como un offset −1 con error. Las especificaciones dicen qué bytes vienen, no qué quiere decir Kafka con ellos.

**Sin prueba formal:**

- Los clientes y el consumer. Todavía no existen, así que las tablas de PostgreSQL están vacías.
- El compilador. El que se compiló aquí viene sin una prueba sobre sí mismo, y confiamos en él.
- El mundo de afuera: la red, Kafka y PostgreSQL. Una prueba cubre lo que nuestro código hace con lo que ellos responden.

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](../docs/adr/0008-proofs-run-outside-github.es-419.md).

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está en [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), bajo la [licencia MIT](../LICENSE), y el [README](../README.es-419.md) dice cómo correrlo.
