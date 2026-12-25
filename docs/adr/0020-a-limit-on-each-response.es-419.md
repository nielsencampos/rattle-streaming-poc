# 20. Un límite para cada respuesta, por encima de cualquier batch válido

[English](0020-a-limit-on-each-response.md) · [Português (Brasil)](0020-a-limit-on-each-response.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una respuesta empieza con su tamaño, en 4 bytes. Si el cliente le creyera, un número equivocado podría pedir 2 GiB. Pero un límite demasiado bajo también es una trampa: Kafka manda el primer batch entero, incluso por encima de los límites del pedido. Un Kafka 4.4.0 real mandó un batch de 2,5 MB a un pedido con límites de 1.000 bytes. Un cliente que lo rechazara se detendría para siempre en ese offset.

## Opciones

- **Usar el `max_bytes` del pedido como límite.** Está mal, como se ve arriba.
- **Ningún límite.**
- **Un límite por encima del mayor batch que un producer puede mandar.**

## Decisión

El límite es una configuración que quien usa tiene que escribir, sin un valor por omisión en el cliente. Recomendamos 100 MiB y 1 KiB, 104.858.624 bytes. Por omisión, Kafka acepta pedidos de 100 MiB como máximo (`socket.request.max.bytes`), así que ningún producer manda un batch mayor. El 1 KiB es para lo que viene alrededor de los `records`. Por omisión, un batch solo puede tener cerca de 1 MiB (`max.message.bytes`), pero cada tópico puede cambiar eso.

El tamaño se verifica antes de reservar memoria. Por encima del límite, o negativo, el cliente se detiene con un error que tiene los dos números. No lo intenta de nuevo, porque vendría la misma respuesta.

Por debajo del límite, la memoria crece a medida que llegan los bytes, y no por el tamaño declarado.

El cliente rechaza un límite que no esté al menos 1 KiB por encima de `partition_max_bytes`.

## Consecuencias

- Un broker con un `socket.request.max.bytes` más alto puede necesitar un límite mayor aquí también. El error dice qué tamaño vino.
- El decodificador copia los `records`, así que el cliente ocupa más memoria que la propia respuesta.
- Que el tamaño se verifica antes se puede probar formalmente. Cuánta memoria se reserva es solo tests y lectura del código, como en la [decisión 15](0015-the-codec-follows-kafkas-readers.es-419.md).
