# 51. Cómo ve PostgreSQL el consumer en Go

[English](0051-how-go-sees-postgresql.md) · [Português (Brasil)](0051-how-go-sees-postgresql.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer en Go usa `pgx` 5.14.0, un cliente escrito en Go, sin libpq. Su código y un PostgreSQL 19 real muestran dónde no hace lo que dicen nuestras decisiones:

| Lo que ocurre | Lo que hace `pgx` |
|---|---|
| El servidor rechaza la conexión | Da el código de PostgreSQL, también para una contraseña incorrecta |
| El servidor no pide contraseña, o no manda la firma | Entra, salvo que se le diga que no |
| El servidor dice cuántas iteraciones tiene SCRAM | Acepta hasta 10.000.000, sin mínimo. Eso es fijo en su código |
| El tiempo se acaba mientras `COMMIT` espera | Pide a PostgreSQL que cancele, por otra conexión. PostgreSQL deja de esperar, y **la transacción queda guardada** |
| El contexto de una llamada se cancela | Se detiene enseguida, también en medio de una transacción |
| El mismo comando viene otra vez | PostgreSQL guarda su plan. Uno hecho con la tabla vacía lee la tabla entera cada vez, también después de que crece |

El caso del `COMMIT` que espera se vio con un `COMMIT` que esperaba un servidor de respaldo que no existe: una vez con un programa desechable, y después en cada ejecución de la prueba que lo repite, más de 25.

## Opciones

- **Para el cliente:** `pgx`; `lib/pq`, por la interfaz de la biblioteca estándar; o un cliente nuestro, como en Rattle.
- **Para las iteraciones:** cambiar el código de `pgx` o aceptar su límite.
- **Para la señal:** un contexto para todo, o uno para lo que puede detenerse y otro para la transacción.
- **Para los planes:** un plan nuevo para cada comando, o una sesión que nunca lee una tabla entera si hay un índice.

## Decisión

**`pgx`, con `require_auth=scram-sha-256`.** Un servidor que no firma se rechaza ([decisión 36](0036-only-a-server-that-signs.es-419.md)). Con un código, decide la lista de la [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md), y no se lee ningún texto de error. Sin código, solo pasan las conexiones perdidas de las decisiones [24](0024-how-the-bytes-of-a-message-move.es-419.md) y [25](0025-how-a-connection-opens-and-closes.es-419.md) y el fin del tiempo.

**El límite de iteraciones es el de `pgx`.** El de la [decisión 37](0037-a-limit-on-the-iterations.es-419.md), de 4.096 a 100.000, es solo del cliente que escribimos nosotros.

**Dos contextos.** La señal cancela el que abre la conexión y lee el offset, también después de "no se sabe". La transacción tiene otro, que solo termina con el tiempo ([decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md)). Los dos tienen el mismo límite de 8 segundos, desde el comienzo del intento.

**Todo problema de `COMMIT` es "no se sabe",** menos una respuesta de gravedad `ERROR` o `ROLLBACK`. El próximo intento lee antes el offset ([decisión 42](0042-after-not-known-read-the-offset.es-419.md)).

**Siempre por un índice.** La sesión tiene `enable_seqscan` apagado, y la regla de los ID busca sus filas por arreglos, y no por uniones. Eso solo cambia el camino, y no el resultado. El tiempo de cada 1.000 eventos, hasta 8.000, en una ejecución de cada uno:

| Cómo | Los primeros | Los últimos |
|---|---|---|
| Con uniones, como se escribió primero | 0,25 s | 1,92 s |
| Con arreglos, y un plan nuevo para cada comando | 0,74 s | 0,48 s |
| Con arreglos, y `enable_seqscan` apagado | 0,18 s | 0,17 s |

**Un índice también puede ser el equivocado.** Eso no bastó. La regla de los ID tenía `AND superseded_by IS NOT NULL`, y con una tabla pequeña que acababa de pasar por `ANALYZE`, PostgreSQL usaba el índice de los punteros para eso, y leía todo ese índice para cada evento. La sesión de planificación lo midió, después de que el consumer en Python tuvo el mismo problema: 1.799.400 filas para 6.000 eventos. La condición ya no está. Un nulo en la lista no encuentra nada, así que el resultado es el mismo: las tablas compartidas y el modelo de los ID lo confirman.

**El texto de la regla ahora es el del consumer en Rattle,** desde el 26/12/2026, por la [decisión 58](0058-one-command-for-the-rule-of-the-ids.es-419.md): los tres consumers usan el mismo, para que la Fase 7 compare los programas, y no el SQL. El que estaba aquí no tenía ningún defecto. `pgx` acepta el nuevo sin ningún cambio, y `enable_seqscan` sigue apagado. La tabla de arriba se midió con el texto de antes.

## Consecuencias

- El pedido de cancelación no deshace una transacción cuyo `COMMIT` está esperando. El consumer no cuenta con él: lee el offset, como después de cualquier otro "no se sabe".
- En ese caso, PostgreSQL deja de esperar el servidor de respaldo. El nuestro no tiene ninguno, así que eso solo importa si se crea uno.
- Un servidor falso puede pedir 1 iteración, y después probar contraseñas contra la prueba en su propia computadora. También puede pedir 10.000.000, y retener al consumer más allá de su límite de tiempo: el cálculo no mira el reloj.
- **Sin salida de errores,** Go abre `/dev/null` en su lugar antes de que empiece el programa. Nada más recibe el número 2, como pide la [decisión 45](0045-one-line-that-may-be-lost.es-419.md), pero las líneas no van a ningún lado y cuentan como escritas.
- Una prueba cuenta las filas que PostgreSQL lee, con cada índice y sin ninguno, a partir de una tabla nueva, de una vacía después de `VACUUM` y de tablas con 1 y con 6 filas después de `ANALYZE`. Con la condición de vuelta, 2.000 eventos leen 1.005.000 filas por los punteros, y falla.
- Una prueba compara el texto de la regla con el del código en Rattle, sin contar los espacios y los tipos.
- Las pruebas necesitan Docker y también `uv`, porque las tablas vienen de las migrations reales.
