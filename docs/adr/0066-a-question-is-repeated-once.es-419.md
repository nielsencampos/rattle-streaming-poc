# 66. Una pregunta se repite una vez

[English](0066-a-question-is-repeated-once.md) · [Português (Brasil)](0066-a-question-is-repeated-once.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Un servidor queda abierto mientras el asistente esté abierto, tal vez por días, con pocas preguntas. En ese tiempo, PostgreSQL puede reiniciarse, y la conexión está muerta cuando llega la próxima pregunta. Los consumers intentan de nuevo por el tiempo que haga falta. Aquí, alguien está esperando la respuesta.

Un error de PostgreSQL también puede tener valores, o detalles de la base de datos, y lo que va al asistente puede repetirse a cualquier persona.

## Opciones

- **Dar el error de inmediato.** La primera pregunta después de cada reinicio de PostgreSQL fallaría.
- **Intentar hasta que funcione.** La persona espera, y no sabe por qué.
- **Repetir una vez, con una conexión nueva.**
- **Para el error:** enviarlo todo al asistente, o una frase fija.

## Decisión

**Si la conexión se cae, el servidor abre otra y repite la pregunta una vez.** Si esa también se cae, o no puede abrirse, el asistente recibe un error. Toda pregunta solo lee, así que preguntar dos veces no cambia nada.

**El asistente recibe una de cuatro frases fijas,** que están en el [contrato](../mcp.es-419.md#cuando-postgresql-falla). El código de PostgreSQL va al log.

**El servidor se inicia sin PostgreSQL,** y se conecta en la primera pregunta. Así el asistente ve las tools, y el error viene con una frase, y no como un servidor que no se inició.

**El contenido de un registro rechazado nunca sale.** `list_rejected_events` tiene el motivo, el lugar en Kafka y el tamaño.

## Consecuencias

- Un error que no es de la conexión, como una contraseña equivocada, no se repite.
- En el peor caso, la respuesta tarda unos 25 segundos: 10 por la primera respuesta que no llega, 5 por la conexión nueva y 10 por la segunda.
- Un servidor quieto guarda una de las 5 conexiones de `tremor_mcp`. Con 5 abiertos, el sexto recibe `the database did not answer`.
- Nada de esto se testeó todavía: no hay servidor.
