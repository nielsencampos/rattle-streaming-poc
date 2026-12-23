# Formato del mensaje

[English](message-format.md) · [Português (Brasil)](message-format.pt-BR.md) · **Español (Latinoamérica)**

Cada mensaje del tópico `earthquakes` es una versión de un terremoto, en bytes. El producer, en Python, lo escribe, y el consumer, en Rattle, lo va a leer. Esta página es el contrato entre los dos.

La clave del mensaje es el `event_id`, en UTF-8. El valor es la versión 1 de este formato: números big-endian, solo enteros, y los campos en este orden, sin nada entre ellos.

| Byte | Campo | Tipo | Qué es |
|---|---|---|---|
| 0 | `version` | `u8` | Siempre 1. |
| 1 | `flags` | `u8` | Bit 0: hay magnitud. Bit 1: hay profundidad. Los demás son 0. |
| 2 | `updated` | `i64` | Cuándo cambió el USGS el evento por última vez, en ms desde 1970, en UTC. |
| 10 | `time` | `i64` | Cuándo ocurrió el terremoto, en ms desde 1970, en UTC. |
| 18 | `latitude` | `i32` | Millonésimas de grado. Negativa es al sur. |
| 22 | `longitude` | `i32` | Millonésimas de grado. Negativa es al oeste. |
| 26 | `depth` | `i32` | Metros. Negativa es por encima del nivel de referencia. 0 si el bit 1 está apagado. |
| 30 | `magnitude` | `i16` | Centésimas. Puede ser negativa. 0 si el bit 0 está apagado. |
| 32 | `event_id` | string | El ID preferido, igual a la clave. |
| - | `other_ids` | array de strings | Los otros ID del mismo evento, en el orden del USGS, sin repetición. |
| - | `place` | string o nulo | Un lugar cerca del evento. |
| - | `magnitude_type` | string o nulo | Cómo se calculó la magnitud, como `ml`. |
| - | `event_type` | string | Como `earthquake` o `quarry blast`. |
| - | `status` | string | `automatic` o `reviewed`. |
| - | `network` | string | La red que es la fuente preferida, como `us`. |

- **String:** el tamaño en bytes, como `i16`, y después el texto en UTF-8. Una nula tiene tamaño -1 y ningún texto. Una vacía tiene tamaño 0.
- **Array:** cuántos elementos, como `i32`, y después cada uno. Uno vacío tiene 0 elementos y nunca es nulo.

Son las strings y los arrays de las versiones anteriores del protocolo de Kafka, así que el código en Rattle del cliente de Kafka se puede usar aquí otra vez.

## Lo que rechaza un decoder

Cada evento se puede escribir de una sola manera. Un decoder rechaza el mensaje completo en estos casos:

- La versión no es 1 o un flag además de los bits 0 y 1 está encendido.
- Un número ausente no es 0.
- Una string o un array tiene tamaño negativo, excepto -1 en las strings que pueden ser nulas.
- Un texto no es UTF-8.
- El mensaje termina demasiado pronto o sobra algún byte al final.

Un texto puede tener cualquier carácter de Unicode, incluso el carácter cero, que PostgreSQL rechaza en un `text`. El validador tiene que verificarlo.

## Del feed al mensaje

- **Los números** se leen como decimales, nunca como punto flotante, así que lo que se redondea es exactamente lo que escribió el USGS.
- **Redondeo:** latitud y longitud a 6 decimales, profundidad a 3 y magnitud a 2. Un empate va al dígito par: 2,345 son 234 centésimas, y 2,355 son 236.
- **El redondeo va antes de los límites.** Una latitud de 90,0000004 llega como 90, que es válida.
- **Los valores imposibles** siguen adelante: quien rechaza una magnitud de 99 es el validador, en Rattle, y no el producer.
- **Un evento que no cabe,** porque le falta un campo obligatorio o porque un número es demasiado grande, se registra en el log, se cuenta y se deja fuera. Los demás siguen.

## Un ejemplo

El evento `av94561928`, con magnitud negativa, ocupa 110 bytes:

| Bytes | Campo | Valor |
|---|---|---|
| `01` | `version` | 1 |
| `03` | `flags` | magnitud y profundidad |
| `000001a2a0537c0a` | `updated` | 1797986155530 ms |
| `000001a2a028b858` | `time` | 1797983352920 ms |
| `03939f17` | `latitude` | 60,006167° |
| `f6dff743` | `longitude` | -153,094333° |
| `00001388` | `depth` | 5000 m |
| `ff9d` | `magnitude` | -0,99 |
| `000a 61763934353631393238` | `event_id` | 10 bytes: `av94561928` |
| `00000000` | `other_ids` | ningún elemento |
| `001e 3631206b6d20454e45206f6620506564726f204261792c20416c61736b61` | `place` | 30 bytes: `61 km ENE of Pedro Bay, Alaska` |
| `0002 6d6c` | `magnitude_type` | 2 bytes: `ml` |
| `000a 65617274687175616b65` | `event_type` | 10 bytes: `earthquake` |
| `0008 7265766965776564` | `status` | 8 bytes: `reviewed` |
| `0002 6176` | `network` | 2 bytes: `av` |

`testdata/message-v1.json` tiene este ejemplo y otros: `valid` tiene el evento del feed, los campos y los bytes. En cambio, `invalid` tiene bytes que se deben rechazar. Las pruebas en Python usan ese archivo, y las pruebas en Rattle también lo van a usar.

Para ver los mensajes del tópico, corre `uv run --env-file ../.env show-messages --last 5` en `python/`.
