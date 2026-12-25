# Diario de la Fase 4: el cliente de PostgreSQL

[English](phase-4.md) · [Português (Brasil)](phase-4.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en el mini PC del responsable del proyecto, así que los tiempos son de esa máquina. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

25/12/2026. Un cliente de unas 60 líneas en Python, que escribe a mano los bytes del protocolo, le hizo preguntas a un PostgreSQL 19.0 real, en un contenedor descartable. Cada caso corrió una vez, salvo que el texto diga más.

**Lo que confirmó el plan.** Después de un error, todo hasta el `Sync` se ignora, y cada `Sync` recibe un `ReadyForQuery`. El `COMMIT` en una transacción que falló responde `ROLLBACK`. Un texto con comillas y `drop table` fue solo un valor. Un texto con el carácter cero da el error `22021`. Una latitud enviada como entero de 4 bytes, y multiplicada por `0.000001` en el SQL, se guardó exactamente como `-90.000000`.

**Lo que sorprendió:**

- **El `COMMIT` sin transacción abierta responde `COMMIT`,** con un aviso. Así que esa palabra sola no dice que algo se guardó.
- **Cuando otro consumer cambió el offset antes, la respuesta es `UPDATE 0`,** que no es un error. Un `COMMIT` enviado junto guardaría los eventos sin el offset. Los dos se volvieron la [decisión 28](../adr/0028-commit-goes-alone.es-419.md).
- **Enviar sin leer traba todo,** después de 194.000 filas. Y un solo comando con arrays, la forma más rápida, rechaza un lote que tiene el mismo terremoto dos veces. Es la [decisión 29](../adr/0029-one-command-per-row-in-groups.es-419.md), con los tiempos.

**PostgreSQL se fue:**

| | `docker restart` | `docker kill`, después `docker start` |
|---|---|---|
| Lo que vio una conexión quieta | El error `57P01`, y después el final | El final, sin mensaje |
| Hasta que respondió de nuevo | 1,3 s | 1,3 s |
| En el medio | `57P03`, conexiones cortadas y rechazadas | Conexiones cortadas y rechazadas |

Es mucho más rápido que Kafka, que tardó 12,5 s después de una muerte. En 3 muertes justo después de la respuesta al `COMMIT`, la fila estaba allí todas las veces. En 3 conexiones perdidas antes de esa respuesta, una cerrada por nosotros y dos por una muerte, la fila también estaba allí. Eso es suerte, y no una regla: el cliente no puede saberlo.

**No se intentó:** un corte de energía real, un disco lleno, un deadlock, y qué hace PostgreSQL con una transacción cuando el cliente desaparece.

## Pull request 1: las decisiones

El responsable del proyecto aprobó siete decisiones, que son los ADR [28](../adr/0028-commit-goes-alone.es-419.md) a [32](../adr/0032-no-password-in-the-tests-until-scram.es-419.md). El primero tiene tres de ellas: cuándo va el `COMMIT`, qué quiere decir "guardado", y quién lo escribe.

Otros dos cambios que pidió el responsable del proyecto vinieron en el mismo pull request:

- **Python 3.15.3,** en lugar de 3.13.18. Los paquetes son los mismos, todos con archivos listos para él. Todos los tests pasaron la primera vez. Ruff pidió un cambio, quitar las comillas alrededor de un tipo, que Python ya no necesita.
- **El plan ya no tiene número de versión.** El proyecto debe terminar por debajo de la v1.0. El archivo ahora es `docs/plan.md`, así que su dirección en el sitio también cambió. La primera migration todavía nombra el archivo viejo en su texto, ya que una migration que está en `main` nunca cambia.

## Pull request 2: una biblioteca para el socket

25/12/2026. La parte del cliente de Kafka que no dice nada sobre Kafka ahora es la biblioteca `line`, como dice la [decisión 31](../adr/0031-one-library-for-the-socket.es-419.md): el reloj, las esperas, los bytes, y cómo se abre y se cierra una conexión. El responsable del proyecto aprobó la especificación antes.

**La duda vino primero.** Un contrato del cliente ahora tiene que hablar de un campo que es privado en otra biblioteca. Un par descartable de bibliotecas pequeñas mostró que puede, y que el compilador sigue rechazando un programa que olvida el socket o que lo cierra dos veces. El código de afuera no puede leer el campo, así que `Socket` tiene una función que da una copia de su línea.

**Qué se movió, y qué cambió:**

- `specs/Line.antt` es el mismo archivo, con una línea `use` cambiada. Las reglas de abrir y cerrar también son las mismas, pero su error ahora se llama `Unopened`, ya que `Fault` tiene errores de Kafka.
- Las funciones públicas del cliente prometen lo mismo que antes, con los mismos errores.
- El `connect` del cliente solo le da un nombre propio a cada error, y empieza en el pedido 1.

**Cómo fue.** La biblioteca nueva se probó en la primera ejecución. El cliente necesitó cinco. Tres lugares tuvieron que seguir los nombres nuevos, y un objetivo más lo cerraba la táctica automática hasta entonces: lo que da `open` después de sus tres pasos. La regla de `connect` ahora tiene una capa más, y la táctica ya no encuentra el camino. La respuesta es un lema de pocas líneas.

**Roto a propósito, diez veces, y rechazado en todas:** el `close` olvidado después de una conexión que falló, el `close` hecho dos veces, una segunda llamada a `connect`, un socket conectado a sí mismo aceptado, el mismo caso con el error equivocado, un límite de tiempo nuevo en cada vuelta, un primer pedido con el número 2, los dos errores cambiados entre sí en el cliente, y el socket olvidado, o cerrado dos veces, en el cliente.

**Todas las comprobaciones de la Fase 3 pasaron de nuevo,** sin ningún cambio en sus scripts: 34 casos de mensajes y 51 de conexiones con un servidor falso, 40 del loop, y 14 con un Kafka real. Solo ponen a prueba: lo que hacen Linux y Kafka sigue siendo una suposición de las pruebas.

**Lo que nada rechaza:** un programa que guarda la copia de la línea y la usa después de que el socket se cerró. El cliente de Kafka solo pide esa copia para hacer un pedido, con la conexión abierta. Este hueco no es nuevo: los números de los descriptores ya eran públicos en `Line`.
