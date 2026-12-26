# 60. Los dos `offsets` de una fila se siguen

[English](0060-the-two-offsets-follow-each-other.md) · [Português (Brasil)](0060-the-two-offsets-follow-each-other.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una fila de `consumer_offsets` tiene el próximo offset por leer y el último registro antes de él ([decisión 41](0041-the-consumer-recognizes-the-log.es-419.md)). Los tres consumers siempre escriben en el primero el segundo más 1 ([decisión 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)). Pero nada en la base de datos lo pedía, y alguien puede cambiar una fila a mano.

La revisión general probó una fila con `next_offset` 9 y `last_record_offset` 4, con un Kafka y un PostgreSQL reales:

| Consumer | Lo que hizo |
|---|---|
| Python y Go | Leyeron desde el offset 4, dejaron afuera los registros del 5 al 8 sin decir nada, y escribieron en el log que se guardaron 7 registros, cuando solo se guardaron 3 |
| Rattle | Se detuvo |

Así que se podían perder registros en silencio, que es lo que este proyecto no hace.

## Opciones

- **Dejarlo como está.** Ningún consumer escribe una fila así.
- **Cada consumer verifica la fila cuando inicia,** como hace el de Rattle. Es la misma regla en un lugar más para cada programa, y un programa nuevo puede olvidarla.
- **La base de datos rechaza la fila.**
- **Contar en el log solo los registros que fueron a la base de datos.** El número quedaría bien en este caso, y mal en otro: una parte que sigue desde la mitad se cuenta entera, una sola vez ([decisión 42](0042-after-not-known-read-the-offset.es-419.md)).

## Decisión

**La tabla rechaza la fila:** `CHECK (next_offset = last_record_offset + 1)`, en la migration 0005. Vale para cualquiera que escriba ahí, también a mano.

**Si ya hay una fila incorrecta, la migration falla** y no cambia nada. No corrige la fila, ya que no puede saber cuál de los dos `offsets` es el correcto, y puede faltar algún registro.

**El código que cuenta los registros en el log no cambia.**

## Consecuencias

- La fila de la tabla de arriba ya no se puede crear mientras la regla esté ahí. Los de Python y Go siguen sin una verificación propia: quien quite la regla trae el problema de vuelta.
- Quien cambie el offset a mano tiene que cambiar los dos números. Si el último registro no es el del log, el consumer se detiene la próxima vez que inicie (decisión 41).
- El de Rattle se sigue deteniendo en una fila así. Para probarlo, `scripts/check_try.py` quita la regla en la base de datos solo de ese grupo de casos.
- Si la migration falla, alguien tiene que mirar la fila. La salida de la decisión 41 también sirve aquí: otro nombre para el tópico, y el producer inicia de nuevo.
