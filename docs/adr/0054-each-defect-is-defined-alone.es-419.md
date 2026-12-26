# 54. Cada defecto se define solo

[English](0054-each-defect-is-defined-alone.md) · [Português (Brasil)](0054-each-defect-is-defined-alone.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 26/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El validador en Rattle dice qué hacer con un record: guardar el evento, rechazarlo por uno de los 18 motivos del [formato del mensaje](../message-format.es-419.md#lo-que-rechaza-un-consumer-y-en-qué-orden), o detenerse. El primer defecto da el motivo ([decisión 46](0046-the-first-defect-gives-the-reason.es-419.md)). Una definición que pregunta una cosa después de la otra sería el programa otra vez, con los mismos errores.

## Opciones

- **Demostrar contra una lista de preguntas, en orden.** Es corta, pero repite el programa.
- **Definir cada defecto solo, y el orden aparte,** como hace la tabla de la página.

## Decisión

**`check` recibe la hora, la clave y el valor de un record,** y da `Event`, `Refused` con el motivo, o `UnknownVersion` con el número. En un `Event`, la profundidad y la magnitud siempre existen.

**`specs/Checked.antt` tiene tres partes:** qué es cada uno de los 18 defectos, sin nada sobre los otros; su orden, como una lista; y qué significa cada respuesta:

- `Refused`: el record tiene ese defecto, y ninguno de los que están antes en la lista.
- `Event`: el valor es un mensaje válido, escrito con exactamente esos bytes, sus campos y la hora del record están en el evento, y el record no tiene ninguno de los 18 defectos.
- `UnknownVersion`: el primer byte es ese número, que no es 1.

**Los defectos del 4 al 18 solo existen en un mensaje válido.** Así, un record de otra versión no tiene ningún defecto, ni siquiera sin clave y sin hora, y siempre detiene al consumer.

Está demostrado que `check` siempre da una respuesta que sirve, que solo una respuesta sirve para cada record, y que todo `Event` está dentro de todos los límites, con un ID que es la clave.

**Un record sin hora tiene que llegar como `None`.** El cliente de Kafka ya cambia el número -1 por `None`. Para `check`, -1 es una fecha: el último milisegundo de 1969.

## Consecuencias

- Un evento bueno no puede ser rechazado, y un rechazo no puede tener otro motivo, a menos que la definición esté mal.
- Un límite, un orden o un texto equivocado en la definición no lo ve la demostración. Lo ven los `records` de `testdata/records-v1.json`, y también las pruebas de cada límite.
- Los textos de los motivos solo se ponen a prueba, contra los de ese archivo.
- Que el programa no se quede sin memoria ni sin pila solo se pone a prueba.
- El SQL, la línea del log y la detención quedan para el consumer.
