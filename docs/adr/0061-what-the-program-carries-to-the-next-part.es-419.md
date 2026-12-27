# 61. Lo que el programa lleva a la parte siguiente

[English](0061-what-the-program-carries-to-the-next-part.md) · [Português (Brasil)](0061-what-the-program-carries-to-the-next-part.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Las piezas del consumer en Rattle se probaron una por una: cómo se corta una parte, cómo se guarda ([59](0059-the-eight-seconds-are-of-the-whole-try.es-419.md)), qué significa un offset y qué oye el cliente de Kafka ([57](0057-the-database-and-the-client-have-two-offsets.es-419.md)). Nada decía todavía que el programa las une bien. Podría leer un offset y decidir con otro, o decirle al cliente que hay más registros guardados de los que hay.

## Opciones

- **Dejar el programa a las pruebas con servidores.** Es corto, pero los errores de este lugar pierden registros.
- **Demostrar todo el programa,** con cada línea del log. La especificación repetiría el código.
- **Demostrar el camino del offset,** desde lo que PostgreSQL respondió hasta lo que oye el cliente, y verificar el resto con servidores.

## Decisión

**El camino del offset está demostrado.** Entre dos partes, el programa lleva la conexión y el offset que tiene la base de datos. Su contrato dice, sobre las llamadas al sistema:

- Cada intento recibe la conexión y el offset que dejó el anterior, y los registros siguientes, en orden. Solo una respuesta de PostgreSQL mueve el offset, o la cuenta de lo que está guardado.
- Lo que oye el cliente es lo que `saved_up_to` da para esa cuenta.
- Después de una parte que guardó algo, solo hay otra si se le preguntó a Linux por las señales, y no mostró ninguna. Un error de `poll` cuenta como ninguna: la próxima consulta ve la señal.
- La entrega siguiente empieza con la conexión y el offset que dejó la última. La primera empieza con los que se leyeron.
- Un registro solo cuenta como ya guardado si es el primero, y el mismo que tiene la base de datos: el mismo offset, el mismo tiempo y la misma clave.

**"No se sabe" se intenta otra vez de inmediato,** lo que lee primero el offset. La segunda vez seguida, el cliente espera, como después de cualquier otra falla que pasa.

**La espera de `trying again` es la del cliente.** El programa guarda el motivo, y solo escribe la línea cuando el cliente dice cuánto va a esperar. Después de una señal no hay línea, porque no hay otro intento.

**Con PostgreSQL caído al comienzo,** todavía no hay cliente. El programa espera por su cuenta: 1 segundo, y luego el doble cada vez, hasta 30.

**Un registro de antes del offset de la base de datos** detiene el programa, con la frase de un registro fuera de orden. El contrato del cliente no lo excluye de un modo que nuestra demostración pueda usar. Por eso el código lo verifica, y nada se guarda encima de lo que ya está allí.

**El programa sale con el código 1** si la salida de errores está cerrada, o si no puede escuchar las señales. Sin la primera verificación, una conexión podría recibir el número 2, y las líneas del log irían a PostgreSQL.

## En qué difieren los tres consumers

| Caso | Rattle | Python | Go | Cómo se sabe |
|---|---|---|---|---|
| Un registro de antes del offset | Se detiene con `Kafka: a record is out of order at offset N`, código 0 | Se detiene con `Kafka: offset N came after M`, código 0 | Igual que Python | Por el código: un Kafka real no hace eso |
| La salida de errores está cerrada | Sale de inmediato con el código 1, y no guarda nada | Sigue sin log, y sale con el código 0 después de SIGTERM | Igual que Python | Los tres se ejecutaron, una vez cada uno |
| No se pueden escuchar las señales | Sale con el código 1 | No se encontró nada para eso | No se encontró nada para eso | Por el código: nadie forzó esa falla |
| Se pierde la respuesta a un `COMMIT` | Intenta otra vez de inmediato, sin línea en el log. Solo escribe `trying again` y espera la segunda vez seguida | Escribe `trying again` y espera 1 s ya la primera vez | Igual que Python | El de Rattle y el de Python se ejecutaron. El de Go sale del código |

- **El registro:** el de Rattle lo compara con el offset de la base de datos, y los otros dos, con la posición de su lector.
- **La salida de errores:** el de Rattle se detiene, y los otros dos siguen sin log. En los dos, `/dev/null` quedó en su lugar, así que ninguna conexión recibe el número 2, que es lo que quiere la [decisión 45](0045-one-line-that-may-be-lost.es-419.md). La [decisión 51](0051-how-go-sees-postgresql.es-419.md) ya lo decía de Go.
- **Las señales:** el de Rattle abre un descriptor para ellas, lo que puede fallar. El código de los otros dos no abre ninguno.
- **La respuesta perdida:** el log de Rattle no muestra la primera, así que una parte que quedó en duda solo una vez parece igual a cualquier otra.

Siguen diferentes: nada cambia en Python ni en Go.

## Consecuencias

- El contrato de `save` del cliente no tiene lugar para la conexión y el offset. Por eso, todo el trabajo está en funciones nuestras, con contratos que los tienen, y `save` y `report` solo llaman a una cada uno. Nada demuestra que solo hacen eso, ni que el programa pasa lo que leyó al comienzo: son tres líneas. Una prueba ve un error en cada una: sin fallas, el programa abre solo una conexión.
- Con la decisión 59, ningún registro se da por guardado sin una respuesta de PostgreSQL, de la primera parte a la última. La única excepción es el registro que se guardó antes de que el programa empezara ([41](0041-the-consumer-recognizes-the-log.es-419.md)).
- No está demostrado, pero sí verificado con servidores reales: qué líneas van al log y cuándo, las esperas del comienzo, y cómo termina el programa.
- Lo que Linux dice de las señales solo se mira entre dos partes. La parte que se está guardando termina antes ([35](0035-a-signal-does-not-stop-a-save.es-419.md)).
