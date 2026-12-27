# 12. Un mensaje binario propio

[English](0012-a-binary-message-of-our-own.md) · [Português (Brasil)](0012-a-binary-message-of-our-own.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer, en Rattle, tiene que leer cada mensaje con una prueba formal de que nunca lee fuera de los límites y nunca confunde un campo. Cuanto más simple es el formato, más corta es la prueba.

## Opciones

- **El JSON del USGS, como vino.** Nada que escribir en Python. En Rattle, un parser de JSON completo, con números en texto.
- **Avro o Protobuf.** Formatos listos, con herramientas. Sus enteros tienen tamaño variable, y un schema tiene que vivir en algún lugar.
- **Un formato propio,** con enteros de tamaño fijo y strings como en las versiones anteriores del protocolo de Kafka.

## Decisión

Un formato propio, descrito byte por byte en [formato del mensaje](../message-format.es-419.md). El código en Rattle que lee strings y arrays para Kafka también los lee aquí. La [decisión 50](0050-the-proof-is-against-how-a-message-is-written.es-419.md) cambió esto: solo los números y los bytes se leen con el mismo código. El primer byte es la versión.

## Consecuencias

- Ningún número es de punto flotante. Cada uno se redondea una vez, en Python, con una regla documentada.
- Cada evento se puede escribir de una sola manera, así que se puede probar que "decodificar y codificar otra vez" da los mismos bytes.
- Ninguna herramienta lista lee estos mensajes. El comando `show-messages` los lee.
- Los dos lenguajes pueden llegar a no coincidir. El archivo `testdata/message-v1.json` tiene ejemplos que los dos tienen que seguir.
- Un campo nuevo exige la versión 2, y el consumer tiene que conocerla antes de que el producer la envíe.
