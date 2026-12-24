# 27. Los `records` de transacciones abortadas y abiertas también vienen

[English](0027-records-of-aborted-transactions-come-too.md) · [Português (Brasil)](0027-records-of-aborted-transactions-come-too.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Un producer puede escribir en Kafka en una transacción, y después confirmarla o abortarla. Los `records` van al log enseguida, en los dos casos. Lo que viene después de ellos es un batch de control, que dice cómo terminó. Cada Fetch dice qué quiere el lector: el nivel de aislamiento 0, `READ_UNCOMMITTED`, es todo; el nivel 1, `READ_COMMITTED`, se detiene antes de la primera transacción abierta, y trae la lista de las abortadas, para que el lector las salte.

Nuestro cliente pide con el nivel 0. Eso solo estaba en el código y en el diario de la Fase 2, y ninguna decisión decía qué significa para quien usa el cliente.

## Opciones

- **Nivel 0:** entregar todos los `records`, y decirlo.
- **Nivel 1:** entregar solo lo que se confirmó. Cambia el pedido, qué `records` elige el cliente y las pruebas formales de eso.

## Decisión

**El nivel 0 se queda.** El producer de este proyecto no usa transacciones, así que para él los dos son iguales.

- Los `records` de una transacción **abortada** se entregan, como cualquier otro.
- Los de una transacción todavía **abierta** también. Puede abortarse después, y nada le avisará a la función.
- Los batches de control siguen ocultos ([decisión 23](0023-what-the-client-checks-and-hands-over.es-419.md)). Así que la función no puede saber qué `records` estaban en una transacción.

El texto de `run`, en el código, también lo dice, para quien usa el cliente y no lee las decisiones.

## Consecuencias

- Quien necesita solo `records` confirmados no puede usar este cliente en un tópico con transacciones.
- Un Kafka 4.4.0 real lo mostró: de tres transacciones con tres `records` cada una, una confirmada, una abortada y una abierta, vinieron los nueve `records`. Un lector con el nivel 1 recibió tres.
- `librdkafka` y el consumidor en Java aceptan cualquiera de los dos niveles, así que el mismo tópico puede verse distinto para ellos.
