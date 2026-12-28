# 35. Una señal no interrumpe la transacción, y una pregunta es un SELECT

[English](0035-a-signal-does-not-stop-a-save.md) · [Português (Brasil)](0035-a-signal-does-not-stop-a-save.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La biblioteca del socket termina cualquier espera cuando llega una señal, como dice la [decisión 24](0024-how-the-bytes-of-a-message-move.es-419.md). El cliente de Kafka quiere eso: lo que estaba leyendo se puede leer otra vez. Una transacción es diferente. Si SIGTERM llega mientras el `COMMIT` espera su respuesta, detenerse allí da "no se sabe", para una transacción que habría terminado en pocos milisegundos.

"No se sabe" cuesta más de lo que parecía. Le preguntamos una vez a un PostgreSQL 19 real: un cliente se fue mientras su `COMMIT` esperaba a un servidor de reserva. El servidor siguió, y una conexión nueva todavía leyó el offset **viejo**. Entonces, leer el offset otra vez no basta para saber.

También había una brecha, que encontró la revisión de la sesión. Una pregunta va fuera de una transacción, así que un `INSERT` enviado como pregunta se guarda en el momento, sin el offset.

## Opciones

Para la señal:

- **Detenerse en el momento,** como el cliente de Kafka. El programa sale antes, y "no se sabe" se vuelve algo común.
- **Detenerse solo antes del `COMMIT`.** No se pierde nada, pero el lote se hace otra vez, y hay un caso más para demostrar.
- **Terminar, con el tiempo límite de `save`.**

Para la pregunta:

- **Confiar en el programa,** como estaba.
- **`BEGIN READ ONLY` alrededor de ella.** PostgreSQL rechaza un `INSERT` allí, con el error `25006`. Cuesta más mensajes en cada pregunta.
- **Declarar la pregunta cuando se abre la conexión,** y aceptar solo un `SELECT`.

## Decisión

**`save` no escucha señales.** Termina con la transacción, o con su tiempo límite. Tanto `open` como `read` todavía se detienen en el momento. El programa ve la señal en su próximo paso, ya que nada la consumió. La despedida tampoco la escucha, y espera como máximo 1 segundo.

**La pregunta se le da a `open`, y tiene que empezar con `SELECT`.** Esa es la única que `read` puede hacer. Desde la [decisión 67](0067-many-questions-by-their-names.es-419.md), puede haber varias, elegidas por su nombre, y cada una todavía tiene que empezar con `SELECT`.

## Consecuencias

- El tiempo límite de `save` tiene que ser menor que el tiempo que da `docker stop`, que es de 10 segundos por defecto. Después de eso el programa se mata, y el final vuelve a ser desconocido.
- Después de "no se sabe", el programa lee el offset otra vez, y el próximo lote todavía puede ser rechazado. Lo que protege los datos es que el offset solo cambia desde el valor que se leyó: `UPDATE … WHERE next = <ese valor>`. PostgreSQL acepta entonces solo una de las dos transacciones. La Fase 5 tiene que escribirlo así.
- `save` ignora la señal dándole a `poll` un descriptor −1, que Linux ignora. Demostrado: que toda espera de `save` lo entrega. Se supone, y se puso a prueba: que Linux de verdad lo ignora.
- Un `SELECT` todavía puede escribir: puede llamar a una función que escribe, y `SELECT … INTO` crea una tabla. Ninguna prueba formal rechaza eso. Un test con un PostgreSQL real muestra esa brecha, para que nadie la olvide.
