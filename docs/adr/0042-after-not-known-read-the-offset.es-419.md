# 42. Después de "no se sabe", primero se lee el offset

[English](0042-after-not-known-read-the-offset.md) · [Português (Brasil)](0042-after-not-known-read-the-offset.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

`save` puede terminar en "no se sabe": el `COMMIT` pudo haber salido, y no llegó ninguna respuesta. La [decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md) dice qué protege los datos, que es el `WHERE` con el offset que se leyó. No dice qué responde la función al cliente de Kafka, que solo conoce `Saved`, `TryAgain` y `Stop`.

Hay un caso más. El primer `COMMIT` todavía puede estar esperando. La conexión nueva lee el offset viejo, intenta la misma parte otra vez, y entonces cambia 0 filas, porque la primera terminó mientras tanto. Eso no es un error, y no hay nadie más ahí.

## Opciones

- **Detenerse, y dejar que el próximo inicio lea el offset.** Cada conexión perdida en un mal momento detendría el servicio.
- **Intentar la parte otra vez enseguida.** El `WHERE` protege los datos, pero la función nunca sabría que la parte está guardada.
- **Leer el offset, y decidir según él.**

## Decisión

Después de "no se sabe", y también cuando el comando del offset cambia 0 filas, la función abre una conexión nueva y lee el offset antes que cualquier otra cosa:

| El offset en la base de datos | Qué significa | Qué hace la función |
|---|---|---|
| Justo después de la parte | La parte está guardada | Sigue |
| Justo antes de la parte | No está guardada, o todavía no | Intenta otra vez |
| Dentro de la parte | Los `records` anteriores a él están guardados | Sigue desde ahí |
| Cualquier otro | Otro programa mueve el offset | Se detiene, con un error |

Si no puede leerlo, responde `TryAgain`, y la próxima llamada empieza con esa misma lectura. Para la primera parte de todas, "justo antes" es que no haya ninguna fila ahí. Si la fila aparece de todos modos, con exactamente el offset del primer record de esa parte, nada de la parte está guardado: la función sigue desde ahí.

Los otros finales siguen la [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md): una conexión perdida, un límite de tiempo o un error que pasa da `TryAgain`, y cualquier otro da `Stop`.

## Consecuencias

- Si otro consumer guardó exactamente la misma parte, la función dice que está guardada. Es verdad: los `records` están ahí, una vez.
- El offset puede estar dentro de la parte después de un reinicio. Matan al programa mientras su `COMMIT` espera, el nuevo lee el offset viejo, y recibe de Kafka más `records` que los que tenía el primero. Entonces el primer `COMMIT` termina. Detenerse ahí detendría el servicio del todo, sin nadie más involucrado. Esto salió de leer las reglas. El 2026-12-27 se ejecutó, con el programa y servidores reales, y siguió desde ahí: `scripts/check_outages.py` lo hace cada vez, en la primera parte de todas, en una sin registros rechazados y en una con ellos.
- El [plan](../plan.es-419.md) dice que el consumer se detiene si el offset no es el que confirmó. Esta decisión dice cuándo pasa eso.
- Dos consumers al mismo tiempo pueden hacer que el otro se detenga. Es mejor que dos que siguen sin saberlo.
- Por demostrar: la función solo dice que una parte está guardada después de una respuesta de PostgreSQL que lo dice, al `COMMIT` o a la lectura del offset.
- Esta decisión pedía un test que quita el `WHERE` y ve el mismo evento dos veces. **Corregido el 2026-12-27:** nadie ve eso. En el reinicio de arriba, el programa nuevo espera las filas del viejo. Después escribe los mismos eventos, y una versión que ya está no cambia nada. Un rechazo que ya está deshace la parte antes del comando del offset. Entonces las tablas y el log quedan iguales sin el `WHERE`, y solo el número de conexiones muestra el error: el programa correcto abre otra para leer el offset. El `WHERE` sigue siendo necesario, para cuando otra persona mueve el offset. Sin el `WHERE`, el programa escribe el suyo encima y dice que la parte está guardada. Con él, el comando cambia 0 filas, y el programa lee el offset y se detiene. `scripts/check_try.py` ve esa diferencia.
- La [decisión 47](0047-a-row-that-is-already-there.es-419.md) corrige esta: antes del comando del offset, un rechazo que ya existe daría un error que detiene al consumer. La fila del primer offset también.
- La [decisión 59](0059-the-eight-seconds-are-of-the-whole-try.es-419.md) dice cómo hace el programa esta lectura, y cuánto puede tardar. El `COMMIT` que termina en el medio de una parte se puso a prueba ahí.
