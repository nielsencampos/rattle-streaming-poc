# 58. Un solo comando para la regla de los ID

[English](0058-one-command-for-the-rule-of-the-ids.md) · [Português (Brasil)](0058-one-command-for-the-rule-of-the-ids.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los tres consumers escribieron su SQL por separado, cada uno a partir de los textos, para que un error de uno no estuviera en todos ([decisión 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)). Funcionó: las tablas salieron iguales, y las diferencias mostraron lo que a cada uno se le había pasado.

La regla de los ID ([decisión 43](0043-an-old-id-points-to-the-current-one.es-419.md)) es el más difícil de los comandos, y sus tres textos eran diferentes. Eso importa ahora por dos motivos:

- **El de Python podía leer un índice entero con cada evento.** PostgreSQL guarda el plan de un comando. Si la tabla casi no tenía filas cuando `VACUUM` o `ANALYZE` la miró, el plan de una sesión que empezaba después de eso recorría todo `earthquakes_pkey`, en vez de ir a `earthquakes_superseded_by_idx`. A partir de una tabla con 1 fila después de `ANALYZE`, 2.000 eventos leyeron 2.109.497 filas. Los datos quedaron bien.
- **La Fase 7 compara los programas.** Con un SQL diferente en cada uno, también compararía el SQL.

El tiempo de cada 1.000 eventos, con cada comando en el consumer en Python, en 9 rondas de 6.000 eventos:

| El comando | Mediana | Desde | Hasta |
|---|---|---|---|
| El de Python, antes | 0,223 s | 0,190 s | 0,252 s |
| El de Go | 0,217 s | 0,192 s | 0,232 s |
| El de Rattle | 0,201 s | 0,178 s | 0,229 s |

## Opciones

- **Cada uno con el suyo,** y solo corregir el de Python. La Fase 7 compararía comandos diferentes.
- **Un solo texto para todos los comandos.** Los otros son simples, y nada mostró que lo necesiten.
- **Un solo texto para la regla de los ID.**

## Decisión

**Los tres consumers usan el comando del de Rattle,** `IDS_SQL` en `rattle/consumer/src/statements.rt`. Fue el más rápido de los tres, por poco: los tiempos se superponen. Solo cambia la forma del parámetro, y entra `::text[]` donde PostgreSQL necesita saber el tipo. Los otros comandos quedan como cada uno los escribió.

**El texto lo compara una prueba en cada lenguaje,** que lee el archivo en Rattle. No cuenta los espacios, la forma del parámetro ni `::text[]`.

## Consecuencias

- Para este comando, esta decisión reemplaza la elección de la decisión 56 de no copiar el SQL y de no comparar su texto.
- **Un error en este comando ahora está en los tres,** y la comparación de los consumers no lo ve. Lo que todavía lo ve no viene de ningún consumer: las tablas de `testdata/records-v1.json`, y un modelo simple y sin SQL, en 150 historiales aleatorios.
- Un cambio en este comando se hace en los tres consumers en el mismo pull request, o la prueba falla.
- En Python, una prueba cuenta las filas leídas, por un índice o no, a partir de tres comienzos: una tabla nueva, una vacía después de `VACUUM`, y una con 1 fila después de `ANALYZE`. Con el comando de antes, el tercero falla.
- Los otros comandos de los tres hacen lo mismo. Solo Rattle convierte los enteros en decimales dentro del SQL ([plan](../plan.es-419.md#un-ensayo-de-la-fase-7)).
