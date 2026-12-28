# 67. Una conexión tiene varias preguntas, elegidas por su nombre

[English](0067-many-questions-by-their-names.md) · [Português (Brasil)](0067-many-questions-by-their-names.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md) le da una pregunta a `open`, y `read` solo puede hacer esa. El consumer no necesita más. El servidor MCP en Rattle tiene siete tools y [ocho consultas](0064-postgresql-writes-the-answer.es-419.md), en una conexión que queda abierta.

También tiene que probar que solo envía las consultas que están escritas en él. Entonces el cliente tiene que decir qué pregunta salió, y no solo que una salió.

## Opciones

- **Una conexión para cada pregunta.** `tremor_mcp` puede tener 5.
- **Preparar la pregunta de nuevo cada vez.** El SQL iría a `read`, que tendría que verificarlo cada vez.
- **Una lista, y la pregunta se elige por su número.** Es corta de probar, pero un número no le dice nada a quien lee el programa, y una consulta nueva en medio de la lista cambia las otras.
- **Una lista, y la pregunta se elige por su nombre,** como ya se elige cada comando de `save`.

## Decisión

**`open` recibe una lista de preguntas, y la conexión la guarda.** Cada una tiene que empezar con `SELECT`, o no se abre nada. El programa da los nombres, y el consumer llama a su única pregunta `question`, el nombre que el cliente usaba antes.

**`read` recibe un nombre, y lo busca solo en esa lista.** Nunca busca entre los comandos de `save`. Si el nombre no está ahí, no se envía nada, la conexión se cierra, una vez, y el error es `NoQuestion`. El nombre de un comando da lo mismo.

**El cliente no verifica que los nombres sean diferentes.** PostgreSQL rechaza el segundo comando con el mismo nombre, con el error `42P05`, y la conexión no se abre.

Esto cambia solo la parte de la decisión 35 sobre una pregunta. Lo que una pregunta puede ser, y lo que hace una señal, siguen iguales.

## Consecuencias

- Probado: lo que `read` envía es la pregunta de la lista que tiene ese nombre, con esos valores. Con un nombre que no está en la lista, no sale nada. Toda pregunta de una conexión empieza con `SELECT`.
- Probado, para el consumer: cualquier pregunta que hacen sus conexiones es la del offset, con el nombre `question`.
- Solo con tests, con un PostgreSQL 19 real: el error `42P05`, para dos preguntas con el mismo nombre y para una pregunta con el nombre de un comando.
- Un nombre equivocado cuesta la conexión. Es un defecto del programa, y no algo que pasa en el uso normal.
- Un `SELECT` todavía puede escribir, como dice la decisión 35.
