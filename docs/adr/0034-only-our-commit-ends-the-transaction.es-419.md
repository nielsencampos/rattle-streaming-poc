# 34. Solo nuestro COMMIT termina la transacción

[English](0034-only-our-commit-ends-the-transaction.md) · [Português (Brasil)](0034-only-our-commit-ends-the-transaction.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 28](0028-commit-goes-alone.es-419.md) dice que solo la biblioteca escribe `BEGIN` y `COMMIT`, y que un error después del `COMMIT` significa "no guardado". Antes de escribir la sesión, le preguntamos por los dos a un PostgreSQL 19 real, una vez cada uno:

| Qué pasa | Qué hace PostgreSQL |
|---|---|
| Los comandos del propio programa son `COMMIT` y después `BEGIN` | Una parte de las filas se guarda, y la transacción parece abierta, como si nada hubiera pasado |
| Dos comandos en un solo texto | Error `42601` |
| `COMMIT` dentro de una función o de un procedimiento, en una transacción | Error `2D000` |
| Falla una regla que solo se revisa en el `COMMIT` | Error `23505` de severidad `ERROR`, y no se guarda nada |
| El proceso se detiene mientras el `COMMIT` espera a un servidor de reserva | Solo un aviso, después la conexión se cierra, y **la fila está allí** |

La primera línea rompe la promesa en silencio. La última muestra que un servidor puede detenerse con la transacción guardada sin que el cliente se entere.

## Opciones

- **Buscar `COMMIT` en el SQL y rechazarlo.** Tiene otros nombres: `END`, `ROLLBACK`, `ABORT`, `PREPARE TRANSACTION`. Una lista de lo que está mal siempre puede olvidar uno.
- **Aceptar solo los comandos que este proyecto necesita,** por su primera palabra.
- **Confiar en quien escribe el SQL.** Nada para escribir, y nada para probar.

Para el final: creer en cualquier error después del `COMMIT`, o solo en los que PostgreSQL da mientras todavía funciona.

## Decisión

**Un comando del programa tiene que empezar con `INSERT`, `UPDATE`, `DELETE`, `SELECT` o `WITH`,** en mayúsculas o no, sin nada antes. Cualquier otro se rechaza antes de enviar algo.

**Después de enviar el `COMMIT`, solo un error de severidad `ERROR` significa "no guardado".** Con `FATAL` o `PANIC`, el servidor detiene la conexión o se detiene él mismo, y el final es "no se sabe".

## Consecuencias

- `CREATE`, `SET`, `MERGE` y un comentario antes del comando se rechazan. Las tablas vienen de las migraciones, así que nada aquí los necesita.
- "No se sabe" cuesta una lectura más del offset, y nunca es falso. Un "no guardado" dicho por error enviaría el mismo lote otra vez.
- Demostrado: que ningún otro comando se envía, cuándo va el `COMMIT`, y qué significa cada final, con cualquier secuencia de mensajes. Se supone: que los comandos con esas cinco palabras nunca terminan una transacción, lo que la tabla de arriba solo puso a prueba.
- Que un `PANIC` puede llegar con la transacción ya en el disco es algo que sabemos de cómo funciona PostgreSQL. Aquí no se provocó.
