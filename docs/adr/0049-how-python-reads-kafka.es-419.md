# 49. Cómo lee Kafka el consumer en Python

[English](0049-how-python-reads-kafka.md) · [Português (Brasil)](0049-how-python-reads-kafka.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer en Python usa `confluent-kafka`, que es `librdkafka`, un cliente en C. Se conecta, pide e intenta otra vez solo. Su documentación y un Kafka 4.4.0 real muestran dónde no hace lo que dicen nuestras decisiones:

| Qué pasa | Qué hace `librdkafka` |
|---|---|
| Una transacción se canceló | De forma predeterminada esconde los `records`, y la [decisión 27](0027-records-of-aborted-transactions-come-too.es-419.md) los entrega |
| El offset no está en el log | De forma predeterminada va al final del log |
| El tópico no existe | Solo lo dice después de 30 segundos |
| Kafka se detiene y vuelve | Una vez, nunca más leyó: 28 segundos después de que Kafka se detuvo, con Kafka de vuelta y un record a la espera, un cliente nuevo tomó su lugar |
| Kafka está caído | Da el mismo error decenas de veces en un segundo |
| Cualquier cosa que decir | Escribe en la salida de error, en un formato propio |

## Opciones

- **Confiar en los valores predeterminados.** Se perderían `records` en silencio.
- **Configurar lo que se puede y vigilar el resto.**

## Decisión

**La configuración** lo dice todo: leer todo, detenerse en un offset que no existe, verificar el CRC, no guardar nada en Kafka y no tener log propio. Las esperas son las de las decisiones 19 y 21.

**Una lectura que se queda quieta.** Después de 30 segundos sin nada, el consumer le pregunta a Kafka, por otra conexión, dónde termina el log. Si hay `records`, cambia el cliente por uno nuevo, en el mismo offset, y avisa. El tiempo es mayor que los 5 segundos en que Kafka puede retener una lectura, para no empezar otra vez sin fin.

**El tópico** se busca en la primera lectura que no trae nada, y los 60 segundos de la [decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md) cuentan desde ahí.

**Los errores** son los de la decisión 21. Cada tipo que pasa va al log una vez en una caída, y otra vez después de 30 segundos.

**Una pregunta que pierde su broker** también pasa. Si Kafka muere mientras el consumer pregunta dónde termina el log, `librdkafka` puede dar `_DESTROY_BROKER`: abandonó el broker, con la pregunta en curso. Después de una conexión que se cae, pregunta otra vez sola, y después de este error no. Entonces el consumer lo avisa en el log, sigue leyendo y pregunta otra vez después de, como máximo, 30 segundos más sin nada nuevo. Esto evita un comportamiento de la biblioteca, y no lo corrige ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)).

**Un offset que vuelve atrás** detiene al consumer. Kafka nunca hace eso.

## Consecuencias

- Después de una caída de Kafka, pueden pasar hasta 30 segundos más antes de que el consumer lea otra vez. Nada se pierde en ese tiempo.
- El próximo offset puede ser distinto del de otro cliente donde hay marcas de transacciones, que solo algunos clientes cuentan. El tópico de la comparación no tiene ninguna.
- Una señal espera la lectura en curso: cerca de 1 segundo, o hasta 2 mientras el consumer pregunta algo.
- La lectura que se quedó quieta parece ser el defecto de `librdkafka` que la [decisión 11](0011-confluent-kafka-for-the-producer.es-419.md) encontró en el producer: olvida su único broker y nunca más se conecta. Se vio una vez aquí, y la causa no se buscó.
- Si el log termina con la marca de una transacción, el consumer abre otra vez la lectura y repite el aviso cada 30 segundos, sin fin: la marca cuenta en el final del log, y nunca viene como un record. Nada se pierde, y nuestro producer no usa transacciones.
- Sin probar: una cuota y un CRC incorrecto. Por la configuración, un CRC incorrecto detiene al consumer.
