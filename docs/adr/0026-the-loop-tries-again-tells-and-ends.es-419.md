# 26. El bucle intenta de nuevo, cuenta lo que pasa y termina

[English](0026-the-loop-tries-again-tells-and-ends.md) · [Português (Brasil)](0026-the-loop-tries-again-tells-and-ends.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Las decisiones 17 a 25 tienen las partes: qué responde la función, cuánto esperar, cómo falla una conexión. El bucle que las une todavía tenía casos abiertos. El SIGTERM puede llegar en cualquier punto, también con `records` esperando en la memoria. Un error puede venir de la propia espera. Y la decisión 18 decía que el fin del cliente no es un evento, así que un programa que solo escribe los eventos nunca diría por qué se detuvo.

También había un problema del lenguaje. En Rattle, un contrato sobre llamadas al sistema pasa a quien llama a la función. Con la primera versión del bucle, no se podía usar ninguna función que guarda en un archivo o en una base de datos.

## Opciones

- **El fin:** solo lo que devuelve la llamada; o también un evento.
- **`Records` ya recibidos, cuando llega el SIGTERM:** descartarlos, ya que el `offset` no avanzó; o entregarlos una vez.
- **Un error del reloj o de `poll` durante una espera:** seguir sin esperar; o detenerse.
- **Los contratos:** solo el de las llamadas al sistema; solo uno sin ellas, con una promesa más débil sobre de dónde vienen los `records`; o dos contratos para cada función que llama a Linux.

## Decisión

**Una conexión, un evento.** Cada conexión que se cierra tiene exactamente un evento después de ella: un nuevo intento o el fin. El fin también es un evento, con el mismo motivo que devuelve la llamada. Esto corrige la [decisión 18](0018-the-client-reports-what-happens.es-419.md). El único fin sin evento es una configuración rechazada: nada empezó, no se hace ninguna conexión, y el programa tiene un error que corregir.

**El `offset`.** El cliente pregunta a ListOffsets por el comienzo del log una vez, si no hay nada guardado. Después de eso, una conexión nueva pide desde donde estaba la última: el `offset` después de los últimos `records` que la función aceptó. El `offset` guardado solo cambia con una respuesta de la función.

**Las esperas** son las de la [decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md). Solo vuelven a 100 ms después de un Fetch bueno, aunque no traiga `records`. Una conexión, un ApiVersions, un Metadata o un ListOffsets que funciona no cuenta, y una cuota tampoco.

**Los 60 segundos** de algo que no existe van de la primera respuesta así hasta la última, sin ninguna de otro tipo entre ellas. Una conexión perdida o un Fetch bueno empieza la cuenta de nuevo.

**Una cuota** cierra la conexión y espera como después de cualquier error que pasa: la mayor entre la espera usual y el tiempo que pidió Kafka, hasta 30 segundos. Su evento tiene ese tiempo, el número del intento y la espera.

**SIGTERM:**

| Cuándo llega | Qué hace el cliente | Qué queda guardado |
|---|---|---|
| En una conexión, un pedido o una espera antes de un nuevo intento | sale enseguida | como antes |
| Con una respuesta entera ya recibida | la entrega una vez, y sale después de la respuesta de la función | lo que dice la función |
| Mientras la función trabaja | espera su respuesta, y sale sin llamarla de nuevo | lo que dice la función |
| En la espera de un `TryAgain`, con `records` todavía en la memoria | sale enseguida, sin llamar a la función de nuevo | `saved_to` |

**Una espera interrumpida**, `EINTR`, continúa con el tiempo que falta. **Cualquier otro error del reloj o de `poll` en una espera detiene al cliente.** Sin esperar, intentaría de nuevo miles de veces por segundo.

**Un `TryAgain` con todo guardado** espera 1 segundo como los otros, y el cliente sigue con el próximo Fetch.

**Dos contratos.** Cada función que llama a Linux tiene un contrato con la lista de las llamadas al sistema, para quien quiere saber exactamente qué se hizo, y uno sin ella, para el bucle. Los dos tienen su propia prueba formal. El bucle y lo que lo llama no tienen la lista de las llamadas, así que están marcados con `#[unconfined]`. Esto cambia la [decisión 1](0001-raw-system-calls-and-pure-codecs.es-419.md), que quería eso solo en la capa fina.

Lo que prueba el segundo es menos. Los `records` que recibe la función son exactamente lo que daría una respuesta bien formada a un pedido desde ese `offset`. No prueba que Kafka mandó esa respuesta, ni que una hora fue la que dio el reloj: sin la lista de llamadas, una prueba formal puede usar una respuesta que nunca existió. Esa parte queda para los tests y la lectura del código. Los contratos con la lista lo siguen diciendo, cada uno de su función.

## Consecuencias

- La función puede guardar en un archivo o en una base de datos.
- Para el propio bucle, la prueba formal no dice qué llamadas al sistema se hicieron, ni que las respuestas son las que mandó Kafka. Un cambio en el bucle necesita los tests y una lectura con cuidado, también cuando la prueba formal pasa. Los tests miran eso desde afuera: los `records` que llegan, y un `close` y un evento para cada conexión.
- La prueba formal de cada una de esas funciones es más larga, porque dice algunas cosas dos veces.
- Lo que la función dice que guardó se toma como verdad. Que los datos estén de verdad ahí depende de quien escribe la función, y la de los tests de aquí guarda los `records` y el `offset` en el mismo archivo, de una vez.
- Después de un SIGTERM con una respuesta en la mano, el tiempo para salir depende de la función.
