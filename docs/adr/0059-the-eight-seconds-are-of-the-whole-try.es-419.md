# 59. Los 8 segundos son de todo el intento

[English](0059-the-eight-seconds-are-of-the-whole-try.md) · [Português (Brasil)](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una señal no interrumpe una transacción ([35](0035-a-signal-does-not-stop-a-save.es-419.md)), por eso la decisión [40](0040-a-large-response-is-saved-in-parts.es-419.md) le dio 8 segundos a cada `save`, por debajo de los 10 de `docker stop`. Pero, después de una respuesta que no se sabe, el programa abre una conexión y lee el offset antes de guardar otra vez ([42](0042-after-not-known-read-the-offset.es-419.md)). Con 8 segundos para cada paso, una señal que llega justo después de la lectura podría esperar mucho más de 10.

La lectura también necesitaba reglas: cuándo hacerla, quién decide con lo que encontró, y qué hacer con una fila que no tiene sentido.

## Opciones

- **Un límite para cada paso.** Cada uno es fácil de elegir, pero lo que ve `docker stop` es la suma.
- **Un plazo para todo el intento,** y cada paso recibe lo que queda de él.

## Decisión

**Un solo plazo.** Un intento tiene 8 segundos, desde el primer paso de la conexión nueva hasta la respuesta a `COMMIT`. El reloj se lee al comienzo, y otra vez antes de cada paso después de la conexión. Si no queda nada, o si el reloj no responde, ese paso recibe 0 y el intento termina.

**Sin conexión, el offset va primero.** Una conexión solo sigue después de una parte guardada, o después de un offset en el medio de la parte. Después de cualquier otro final se cierra, y el próximo intento abre otra, lee el offset, y le da a `settle` ese offset y ningún otro. La transacción solo empieza si `settle` dice que sí.

**El programa recuerda una cosa más entre dos intentos:** si el último terminó en un rechazo que ya estaba ahí ([47](0047-a-row-that-is-already-there.es-419.md)). Con el offset todavía en el mismo lugar, eso es otro log.

**Una señal** interrumpe la conexión y la lectura en el momento. Nunca interrumpe una transacción.

**Una fila que no tiene sentido detiene al consumer:** un offset que no es el que sigue al del último registro, o un número que no tiene 8 bytes. Solo el consumer escribe ahí, así que adivinar podría perder registros.

**Un mensaje de PostgreSQL** puede tener tantos bytes como una respuesta de Kafka: 104.858.624. La fila del offset tiene la clave de un registro, que puede ser grande.

## Consecuencias

- Demostrado, sobre las llamadas al sistema: una parte solo se da por guardada después de una de dos respuestas de PostgreSQL, a `COMMIT` con los comandos de esa parte, o a la pregunta del offset, con el que sigue a su último registro.
- Demostrado: cada paso después de la conexión recibe 0, o como máximo lo que queda de los 8 segundos desde la primera lectura del reloj.
- Demostrado: una conexión nunca se pierde, y un intento que tiene conexión no abre otra.
- No demostrado, pero puesto a prueba con un PostgreSQL real: qué columna es cada valor de la fila, que la fila es la de este tópico y esta partición, y que los comandos que la conexión prepara son los de las partes. El contrato dice que prepara alguna lista, y no cuál, porque una especificación en Rattle no puede nombrar una constante hecha de estructuras.
- En el peor caso, el programa sale unos 9 segundos después de una señal: los 8 de una transacción que acaba de empezar, y 1 de la despedida.
- Con la lectura, una transacción tiene menos de 8 segundos. Si la conexión está así de lenta, el intento siguiente también lo estará, y nada avanza hasta que PostgreSQL mejore.
