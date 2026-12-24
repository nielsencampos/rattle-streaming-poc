# 16. El codec lee todos los batches, y el cliente elige qué entregar

[English](0016-the-codec-reads-all-the-client-chooses.md) · [Português (Brasil)](0016-the-codec-reads-all-the-client-chooses.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una respuesta de Fetch trae record batches v2, y Kafka 4.4.0 los lee en tres lugares. `ByteBufferLogInputStream.nextBatch` divide los bytes en batches, `DefaultRecordBatch` y `DefaultRecord` leen uno, y el consumidor, `CompletedFetch`, elige qué llega a la aplicación. Tres casos necesitan una regla:

- El broker respeta su límite de bytes, así que el último batch puede venir cortado. `nextBatch` se detiene ahí sin error. Aun así, rechaza un largo declarado menor que 14, y un magic que no sea 0, 1 o 2, cuando ya llegó.
- El broker manda batches enteros. Un batch puede empezar antes del offset pedido, y entonces sus primeros `records` vienen también. La respuesta capturada desde el offset 2 tiene los `records` de los `offsets` 0 y 1.
- Un batch de control marca el fin de una transacción. `CompletedFetch` nunca lo entrega, pero pasa el próximo offset a después de él.

## Opciones

- **El batch cortado:** rechazarlo, como error; detenerse sin error y revisar lo que llegó como Kafka (largo de al menos 14); o detenerse sin error y revisar un largo de al menos 49, ya que el batch v2 más chico tiene 61 bytes, 12 de ellos antes de lo que cuenta el largo.
- **Los `records` antes del offset y los batches de control:** el codec los descarta, lo que exige el offset pedido y obliga a guardar el último offset de un batch descartado; o el codec entrega todo, y el cliente de la Fase 3 elige.

## Decisión

- Un último batch cortado no es error. El codec entrega los batches enteros y `cut`, los bytes después de ellos. En esos bytes revisa lo que ya llegó: un largo declarado de al menos 49, y un magic 2, cuando ya está. Eso es más estricto que Kafka, que acepta de 14 a 48 en un batch cortado. Ningún broker escribe un batch tan chico.
- El codec entrega todos los batches enteros, también los de control, con `control` marcado, y todos los `records`, también los anteriores al offset. El cliente de la Fase 3 salta los `records` debajo del offset que pidió y oculta los batches de control.

## Consecuencias

El codec sigue recibiendo bytes y devolviendo valores (ADR 1), y las pruebas dicen que entrega exactamente lo que traen los bytes. Estas reglas vienen de Kafka, y nada las prueba. El cliente de la Fase 3 tiene que seguirlas:

1. Un `cut` mayor que 0 sin ningún batch entero no puede volverse un nuevo pedido igual, para siempre: es error. Un largo corrupto también se ve así, porque el batch parece cortado.
2. El próximo offset a pedir es `base_offset + last_offset_delta + 1` del último batch, y no el offset de su último record. Eso vale incluso con 0 `records` o en un batch de control. Esa suma, y el `base_offset + offset_delta` de un record, pueden desbordar el `int64`: quien suma revisa.
3. Con `log_append_time`, la hora de todos los `records` es `max_timestamp`. Sin él, es `base_timestamp + timestamp_delta`.

Un solo batch malo, con el CRC32C equivocado por ejemplo, es error para toda la respuesta, y no sale ningún record, ni los de los batches buenos antes de él.
