# 50. La demostración es contra la forma de escribir el mensaje

[English](0050-the-proof-is-against-how-a-message-is-written.md) · [Português (Brasil)](0050-the-proof-is-against-how-a-message-is-written.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El decodificador en Rattle convierte los bytes de un record en los campos de la [versión 1](../message-format.es-419.md). La [decisión 46](0046-the-first-defect-gives-the-reason.es-419.md) necesita tres casos separados: un mensaje, uno mal formado y una versión desconocida, que detiene al consumer. Una demostración dice que el programa hace lo que dice una definición. Si la definición es otro decodificador, el mismo error puede estar en los dos, y un decodificador que rechaza bytes buenos también pasa.

La [decisión 12](0012-a-binary-message-of-our-own.es-419.md) dice que el código en Rattle que lee strings y arrays para Kafka también los lee aquí. Al hacer el decodificador, eso resultó incorrecto: en los mensajes de Kafka, cualquier tamaño negativo es una string nula, y aquí solo lo es -1.

## Opciones

- **Demostrar contra una definición que lee.** Es corta, pero repite el programa.
- **Demostrar contra una definición que escribe,** y mostrar que la lectura encuentra lo que se escribió, y nada más.
- **Para UTF-8:** una definición nuestra o la de la biblioteca de Rattle.

## Decisión

**Tres respuestas.** `decode` da el mensaje, `UnknownVersion` con el número, o `Malformed`, que no dice qué está mal. Ningún byte también es `Malformed`, pero su motivo es otro, `empty message`: quien lo llama revisa eso antes.

**La definición solo escribe.** `specs/Written.antt` sigue la tabla del formato, campo por campo, y dice qué mensajes son válidos: los números y los tamaños caben, y los textos son UTF-8. Está demostrado que:

- Un mensaje devuelto es válido y se escribe con exactamente los bytes que llegaron.
- Todo mensaje válido se encuentra en sus bytes, así que nunca se rechazan bytes buenos, y dos mensajes nunca tienen los mismos.
- `Malformed` significa ningún byte, o un primer byte 1 sin ningún mensaje válido que tenga esos bytes.

**La definición de UTF-8 es la de la biblioteca de Rattle,** que sigue la sección 3.9 del estándar Unicode. Un error en ella estaría en el programa y en la demostración. Por eso, las pruebas comparan `decode` con Python: todas las secuencias de 1 y 2 bytes, y los límites de las de 3 y 4.

**Solo `rattle/wire` se comparte con el cliente de Kafka,** los números y los bytes. Las strings se leen con código propio. Eso es lo que cambia en la decisión 12.

**Lo que no es un defecto aquí:** el carácter cero, un ID vacío o repetido, un número fuera de los límites y cualquier `status`. El carácter cero, el `event_id` vacío y los límites tienen un motivo en la decisión 46, y lo da el validador.

## Consecuencias

- Un error en la definición, como dos campos en el orden equivocado, no lo ve la demostración. Lo ven los ejemplos de `testdata/message-v1.json`.
- La cantidad de ID viene del mensaje, y no reserva memoria.
- Que el programa no se quede sin memoria ni sin pila solo está puesto a prueba, con 100.000 ID.
