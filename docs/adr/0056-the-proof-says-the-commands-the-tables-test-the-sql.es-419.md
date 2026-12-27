# 56. La demostración dice qué comandos tiene una parte, y las tablas ponen a prueba el SQL

[English](0056-the-proof-says-the-commands-the-tables-test-the-sql.md) · [Português (Brasil)](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer en Rattle transforma una parte del tópico en los comandos de una transacción. Las reglas están en las decisiones [5](0005-the-offset-lives-with-the-data.es-419.md), [40](0040-a-large-response-is-saved-in-parts.es-419.md), [43](0043-an-old-id-points-to-the-current-one.es-419.md) y [47](0047-a-row-that-is-already-there.es-419.md). Una demostración puede hablar de los comandos y de sus valores, pero no de lo que PostgreSQL hace con un texto de SQL. Y fue en el SQL donde los consumers en Python y Go tuvieron los errores más lentos ([48](0048-how-python-sees-time-and-errors.es-419.md) y [51](0051-how-go-sees-postgresql.es-419.md)).

## Opciones

- **Copiar el SQL de Python o de Go.** Un error en uno estaría en todos, y la comparación no lo vería.
- **Una prueba que compara los textos del SQL.** Dos textos distintos pueden hacer lo mismo, y lo que importa es lo que queda en las tablas.
- **Un modelo de PostgreSQL en la demostración.** Mucho más para escribir y en qué confiar que los seis comandos.
- **SQL escrito de nuevo a partir de los textos, comandos con demostración, y tablas puestas a prueba con un PostgreSQL de verdad.**

## Decisión

`rattle/consumer` no hace IO. `read` le pregunta al validador qué hacer con un registro, `rows` da los comandos de una parte, y `STATEMENTS` tiene los seis textos de SQL, escritos a partir de las decisiones y del [modelo de datos](../data-model.es-419.md), sin mirar los de Python y Go.

- **Un evento** tiene tres comandos: el terremoto, si es más nuevo, la versión y la regla de los ID. **Un rechazo** tiene uno, que debe agregar exactamente 1 fila. Un registro sin valor se rechaza con un `payload` de 0 bytes, y no con un nulo.
- **El offset** es el último comando, y debe cambiar exactamente 1 fila. Siempre es el del último registro de la parte más 1. Si el último registro no tiene hora o clave, un nulo va en su lugar.
- **Los registros de una parte vienen en orden,** y quien llama a `rows` tiene que demostrarlo: el primer offset no es menor que el que tiene la base de datos, y cada uno de los otros es mayor que el anterior. Puede haber huecos. `rows` no los ordena ni busca el offset mayor, porque eso escondería un error.
- **Los números van como enteros,** como en el mensaje, y el SQL los convierte en decimales. Los ID van como un solo `text[]` en binario.
- **Las filas se buscan por arrays,** y no por `join`, y nada dice `IS NOT NULL` sobre `superseded_by`.

## Consecuencias

- Probado: cada registro tiene todos sus comandos en la parte, en orden; un comando que guarda un terremoto siempre tiene los valores de un evento dentro de todos los límites; el offset es el último comando, y ningún otro es del offset; los valores son los del registro, con las horas en microsegundos desde 2000, y ninguna cuenta se desborda. Un registro de versión desconocida nunca entra en una parte.
- Del orden, está probado que ningún registro está dos veces en una parte, y que el nuevo offset es mayor que el que está allí. Si el contrato del cliente de Kafka no da el orden, el programa del consumer tiene que verificarlo, y detenerse con un error claro.
- La [decisión 58](0058-one-command-for-the-rule-of-the-ids.es-419.md) cambia esto para el comando de los ID: los tres consumers usan el mismo texto, el de Rattle, y hay tests que lo comparan.
- El SQL es fijo, en constantes del programa. Lo que viene de Kafka solo está en los valores.
- No probado: qué hace PostgreSQL con el SQL, y a qué columna va cada `$`. El texto del motivo de un rechazo tampoco está demostrado, solo puesto a prueba. Con `occurred_at` y `updated_at` intercambiados en el SQL, la demostración acepta. `scripts/check_sql.py` lo ve, con un PostgreSQL 19 de verdad: las tablas de `testdata/records-v1.json` en partes de 1, 7 y 1.000 registros, 150 historiales aleatorios de los ID, en una base de datos que ordena los textos de otra manera, las partes que hay que deshacer, y cuántas filas lee cada evento, también en tablas que crecieron después de hacer los planes.
- El CI no tiene el compilador de Rattle, así que un programa de prueba en Python ejecuta allí estos mismos casos, con el SQL que lee del archivo en Rattle.
- `rattle/consumer/keeper` es un programa solo para estas pruebas. Leer Kafka, leer el offset, reintentar y el log vienen con el programa del consumer.
