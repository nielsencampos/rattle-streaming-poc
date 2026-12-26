# 57. La base de datos tiene un offset, y el cliente de Kafka tiene otro

[English](0057-the-database-and-the-client-have-two-offsets.md) · [Português (Brasil)](0057-the-database-and-the-client-have-two-offsets.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El cliente de Kafka le pregunta a la función que guarda hasta dónde guardó, y la demostración exige que esa respuesta sea exactamente la posición del programa ([17](0017-the-function-says-how-far-it-saved.es-419.md)). Pero la base de datos siempre tiene el offset que sigue al último registro guardado, y nunca el próximo offset del cliente ([56](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)). Los dos son diferentes cuando el final de una respuesta no tiene nada para leer. Con los registros 10, 11 y 12, y marcas de transacciones en 13 y 14, la base de datos tiene 13 y el cliente sigue desde el 15.

El programa también tiene que decidir qué hacer después de un intento que no dijo que guardó. Las reglas están en las decisiones [40](0040-a-large-response-is-saved-in-parts.es-419.md), [41](0041-the-consumer-recognizes-the-log.es-419.md), [42](0042-after-not-known-read-the-offset.es-419.md) y [47](0047-a-row-that-is-already-there.es-419.md), en palabras.

## Opciones

- **Decirle al cliente el offset de la base de datos.** Con `TryAgain` esperaría 1 segundo por nada, y `Saved` siempre quiere decir el próximo offset del cliente.
- **Escribir en la base de datos el próximo offset del cliente.** La decisión 56 dice que no: el último registro antes del offset dejaría de ser el que está a su lado.
- **Tener dos números, y demostrar que ningún registro queda entre ellos.**

## Decisión

**Dos números.** El programa tiene el offset de la base de datos, para el `WHERE` de la próxima parte, y la posición que le dijo al cliente. Después de una parte:

- Con todos los registros guardados, responde `Saved`, y la posición es el próximo offset del cliente.
- Con algunos guardados, la respuesta tiene el offset del primer registro que no se guardó, también cuando ese es de una versión desconocida.

**Las decisiones son funciones sin IO**, en `rattle/consumer`: `take_part` corta la próxima parte, `is_last` reconoce el último registro, `settle` es la tabla de las decisiones 42 y 47, y `saved_up_to` es la respuesta al cliente. El programa solo hace lo que ellas dicen.

**El orden no se verifica durante la ejecución.** El contrato del cliente ya entrega registros en orden, cada offset mayor que el anterior, y un lema dice que eso es lo que `take_part` exige, también de los registros que quedan después de una parte. La decisión 56 había dejado este punto abierto.

## Consecuencias

- Demostrado, para cualquier registro: una parte tiene los primeros, en orden, al menos uno y como máximo lo que se pidió. Solo termina antes de eso al final de los registros, o antes de uno de versión desconocida. El error de versión desconocida solo viene cuando ese es el primer registro, y por eso todo lo anterior ya está guardado.
- Demostrado: `settle` solo dice que una parte está guardada si el offset que se leyó es el que sigue a su último registro. Con un offset en el medio, los registros anteriores a él son los que cuenta, y los otros, al menos uno, pueden ser una parte después de él.
- Demostrado: lo que se le dice al cliente está entre el comienzo y el próximo offset. Todo lo guardado está antes, y todo el resto está ahí o después. Después de que una parte de esos registros se guarda, nunca es menor que el offset de la base de datos, y ninguno de ellos queda entre los dos.
- No demostrado aquí: que el offset que se leyó es el que tiene la base de datos, y que el programa llama a estas funciones. Eso viene con el programa.
- Después de reiniciar, el cliente lee otra vez las marcas de transacciones, lo que no hace daño.
