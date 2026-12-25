# 17. La función dice hasta dónde guardó

[English](0017-the-function-says-how-far-it-saved.md) · [Português (Brasil)](0017-the-function-says-how-far-it-saved.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Quien usa el cliente entrega una función que guarda los `records`, y nunca escribe el loop. El cliente solo puede avanzar después de un sí. Pero sí o no es poco: la función puede guardar los primeros `records` de un batch y entonces encontrar uno que tiene que detener todo, como un mensaje de versión desconocida. Si solo pudiera decir "detente", los `records` anteriores a ese estarían guardados, pero no contados.

## Opciones

- **Una closure que responde sí o no.** Es simple, pero no dice hasta dónde llegó. Rattle tampoco deja pasar una función que solo tiene contrato de IO.
- **Un trait cuyo método responde hasta dónde guardó.** El trait puede tener un valor que solo existe en la prueba formal: la posición antes de la cual todo está guardado.
- **Verificar la respuesta al correr**, o **poner sus límites en el contrato**, para que la prueba formal rechace una equivocada.

## Decisión

Quien usa implementa un trait. Su método recibe los `records` de una respuesta, el offset donde empiezan y el próximo offset después de ellos, y responde una de tres cosas:

- `Saved`: todos, hasta el próximo offset.
- `TryAgain { saved_to }`: todo lo anterior a `saved_to` está guardado. El cliente mantiene los `records` en memoria, espera 1 segundo, después el doble cada vez, hasta 30, y entrega lo que falta. La espera vuelve al comienzo cuando la función avanza.
- `Stop { saved_to, reason }`: todo lo anterior a `saved_to` está guardado, y el cliente se detiene con ese motivo, cuyo tipo es de quien usa.

`saved_to` es el próximo offset a leer. Para un mensaje que no se puede leer, es el offset de ese mensaje, así que la próxima ejecución se detiene en el mismo lugar.

La prueba formal tiene tres partes:

- **Lo que el cliente prueba en cada llamada:** todo record está desde el comienzo en adelante y antes del próximo offset, y nada de lo guardado viene después del comienzo.
- **Lo que su loop prueba en cada vuelta:** entre lo guardado y el comienzo no hay ningún record para la aplicación. Sin eso, un prototipo que saltaba los `records` que dejaba un `TryAgain` pasó la prueba formal ([diario](../journal/phase-3.es-419.md)). Lo que no prueba, que las respuestas son las que mandó Kafka, está en la [decisión 26](0026-the-loop-tries-again-tells-and-ends.es-419.md).
- **Lo que la función tiene que probar:** `saved_to` no está antes del comienzo ni después del próximo offset, y su posición es exactamente `saved_to`.

La prueba formal rechaza un `saved_to` fuera de esos límites, así que nada lo verifica al correr.

**Una respuesta solo con batches de control** no tiene nada que entregar. El offset avanza en memoria y se guarda con los próximos `records`. Al reiniciar, esos batches se leen de nuevo, sin daño.

**SIGTERM.** El programa crea el `Signals`, antes que nada, y se lo presta al cliente: una biblioteca no debe cambiar las señales del proceso, y el consumer de la Fase 5 también va a abrir PostgreSQL. Una señal durante la función espera su respuesta, y entonces el cliente sale, sea cual sea la respuesta. Una señal durante cualquier espera, también la de un `TryAgain`, la termina en el acto, sin un nuevo intento. El cliente devuelve el offset hasta donde todo está guardado.

## Consecuencias

- La garantía llega a quien usa por lo que el cliente prueba en cada llamada. Desde la [decisión 26](0026-the-loop-tries-again-tells-and-ends.es-419.md), el loop también tiene un final, y su contrato dice qué está guardado ahí. Que termina no tiene prueba formal.
- Que los `records` estén de verdad en la base es la palabra de la función. El cliente no puede verlo.
- Un programa compilado sin las pruebas formales no tiene ninguna garantía, ni siquiera sobre `saved_to`.
- Que no falte ningún record también depende de que Kafka mande todos los que tiene. Eso es una suposición.
- La función hace su propio IO, así que ningún contrato lista todas las llamadas al sistema del loop.
- Una función que nunca responde retiene el SIGTERM. El límite de tiempo de PostgreSQL es trabajo de la Fase 5.
- En nuestro consumer, solo un mensaje de versión desconocida detiene al cliente. La [decisión 39](0039-what-is-refused-and-what-stops.es-419.md) dice qué pasa con los demás que no se pueden leer.
