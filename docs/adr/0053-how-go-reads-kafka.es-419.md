# 53. Cómo lee Kafka el consumer en Go

[English](0053-how-go-reads-kafka.md) · [Português (Brasil)](0053-how-go-reads-kafka.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer en Go necesita un cliente de Kafka. El de Python usa `librdkafka`, y una vez no volvió a leer después de una caída, sin causa conocida ([decisión 49](0049-how-python-reads-kafka.es-419.md), [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). `franz-go` 1.22.5 está escrita en Go, sin nada de `librdkafka`. Programas desechables la hicieron pasar por caídas antes de cualquier código:

| Lo que se hizo | Lo que se vio |
|---|---|
| Un Kafka 4.4.0 real muerto 6 veces, detenido 6 y congelado 3, con 8 lectores cada vez | Todos los lectores volvieron solos, con todos los `records`, en orden. El más lento recibió un record nuevo 6,1 s después de que entró en el log, y 10,1 s después de un congelamiento |
| Un broker falso que dice que no tiene ninguno, se va por 2 s y vuelve, 60 veces | Todos los lectores volvieron en 10 s o menos |

Cero de 120 es una buena señal, y no una prueba. Por su código y en pruebas, la biblioteca también hace esto:

| Lo que ocurre | Lo que hace `franz-go` |
|---|---|
| El offset no está en el log | Salta a otro, salvo que se le diga que no |
| Kafka anuncia una dirección | Va hacia allí |
| Kafka no está | No dice nada, salvo que un gancho pregunte |
| Una transacción termina | Esconde su marca, salvo que se le diga que no |
| El tópico se crea de nuevo con el consumer en marcha | Pide por la identidad del tópico, así que Kafka lo rechaza. Ningún protocolo más viejo ve esto |
| Un lote está comprimido | Lo abre |
| Un lote repite un offset | Por su código, deja fuera los `records` repetidos, en silencio |

## Opciones

- **Para el cliente:** `franz-go`; `confluent-kafka-go`, que es `librdkafka` otra vez; `sarama` o `kafka-go`, que no se midieron.
- **Para un lector que se queda quieto:** nada; un cliente nuevo en su lugar, como en Python; o salir, y dejar que Docker inicie el programa otra vez.
- **Para las marcas de transacción:** esconderlas, o pedirlas.

## Decisión

**`franz-go`, con toda la configuración escrita:** leer todo, también las transacciones canceladas ([decisión 27](0027-records-of-aborted-transactions-come-too.es-419.md)); nunca saltar a otro offset; solo `127.0.0.1`, por IPv4, sin importar lo que Kafka anuncie; y las esperas y los límites de las decisiones 19, 20 y 21.

**Un lector que se queda quieto.** Después de 30 segundos sin nada, el consumer pregunta a Kafka, por una conexión propia, dónde termina el log. Si hay `records` en espera dos veces seguidas, y nada llega entre ellas, sale con el código 1. Cualquier record, y una pregunta sin respuesta, empiezan la cuenta de nuevo. También un tópico que falta, que tiene su propio límite.

**Las marcas de transacción también vienen, y solo mueven la posición.** Cuentan en el final del log. Sin ellas, un log que termina con una parecería tener `records` que nunca llegan, y el programa se iniciaría otra vez sin fin.

**Un offset nunca vuelve atrás.** Cada record que entrega la biblioteca, también las marcas, tiene que venir después del anterior. Si no, el consumer se detiene con `stopped: Kafka: offset N came after M`, y no guarda nada de esa entrega. Los huecos son normales. No los pone en orden ni deja uno fuera, lo que escondería un error. Esto se agregó el 26/12/2026.

**Un tópico creado de nuevo** da el error `UNKNOWN_TOPIC_ID`. Un Kafka que está iniciando también podría darlo, así que tiene los 60 segundos de un tópico que falta. Después, el consumer se detiene con `stopped: Kafka: UNKNOWN_TOPIC_ID: …`. En el próximo inicio, la [decisión 41](0041-the-consumer-recognizes-the-log.es-419.md) dice que es otro log.

**Un error que nadie esperaba** es `broke: KIND at PLACE`, con el código 1, como en Python.

**Ninguna variable del propio PostgreSQL.** El programa quita de su entorno toda variable que empieza con `PG`, como `PGSERVICE` y `PGOPTIONS`: `pgx` las leería.

## Consecuencias

- Un lector mudo de verdad tarda unos 60 segundos en salir, y vuelve por Docker. Esto se probó reteniendo las respuestas de un Kafka real, porque la biblioteca nunca se vio muda.
- **Un pánico dentro de una goroutine de la biblioteca no se puede capturar.** Termina el programa con el código 2 y el texto de Go, en muchas líneas y fuera de nuestro formato. Docker lo inicia otra vez.
- Un lote comprimido se lee, y un offset repetido en un lote se pierde en silencio: la biblioteca lo deja fuera antes de nuestra comprobación, que solo ve lo que ella entrega. El cliente en Rattle se detiene en los dos casos. Nuestro tópico no tiene compresión, y nuestro producer no repite ningún offset. Si otro lo hiciera al final del log, el consumer vería `records` que nunca llegan, y se iniciaría otra vez cada minuto hasta que alguien mire.
- Después de una marca, el offset en la base de datos es el que sigue al último record, y no a la marca. El próximo inicio lee la marca otra vez.
- Una caída se cuenta una vez para cada tipo de error, y otra vez cada 30 segundos.
- Cerrar la biblioteca puede tardar 2 segundos con un Kafka que no responde. El programa solo espera medio segundo, para quedar dentro de los 10 de `docker stop`.
- Sin probar: una cuota, un CRC incorrecto y un corte de energía. Docker iniciando el programa otra vez está probado, con la imagen que vino después.
