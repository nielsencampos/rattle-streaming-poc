# 11. confluent-kafka para el producer

[English](0011-confluent-kafka-for-the-producer.md) · [Português (Brasil)](0011-confluent-kafka-for-the-producer.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El producer está en Python, y el cliente que este proyecto escribe en Rattle solo lee. Los batches tienen que llegar sin compresión, ya que el cliente en Rattle no descomprime.

## Opciones

- **`kafka-python`.** Todo en Python, fácil de leer y de instalar.
- **`aiokafka`.** Para programas con `asyncio`. El nuestro hace una cosa a la vez.
- **`confluent-kafka`.** Una capa en Python sobre librdkafka, una biblioteca en C que usan muchos lenguajes.

## Decisión

`confluent-kafka` 2.16.2, con `acks=all`, `enable.idempotence=true` y `compression.type=none`. El tópico también tiene `compression.type=uncompressed`, así que ni otro producer puede traer batches comprimidos.

**Un producer sin respuesta se cambia.** Si algún mensaje no tiene respuesta después de 30 segundos, el programa abandona lo que quedó, lo avisa en su log y crea un `Producer` nuevo. Solo lo que el broker confirmó cuenta como enviado, así que el resto va otra vez en la próxima lectura del feed.

El motivo es un defecto de `librdkafka` 2.16.0, la [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301), todavía abierta. Un Kafka que se está deteniendo puede decir que no hay ningún broker, y que nadie lidera el tópico. La biblioteca entonces quita el único broker que conoce y, según una carrera, nunca más se conecta. No da ningún error. Su propia opción para esto, `metadata.recovery.rebootstrap.trigger.ms`, no ayudó.

## Consecuencias

- Los reintentos de la biblioteca no repiten un mensaje ni cambian el orden, gracias a la idempotencia.
- Eso vale para un mismo `Producer`. Uno nuevo puede repetir un mensaje que Kafka tiene y no pudo confirmar, y enviarlo después de otros más nuevos. El consumer ignora lo que ya tiene, y una versión vieja nunca reemplaza a una más nueva.
- Después de un reinicio, todo lo que está en los feeds va otra vez, y el consumer ignora lo que ya tiene.
- Una versión de un evento cuenta como enviada solo cuando el broker la confirma. Hasta entonces, el feed se pide completo otra vez.
- Hay código C en el producer. Nada sobre el producer se prueba formalmente, así que ninguna afirmación del proyecto depende de él.
- Una prueba lee los archivos de Kafka y verifica que los batches no tienen compresión.
