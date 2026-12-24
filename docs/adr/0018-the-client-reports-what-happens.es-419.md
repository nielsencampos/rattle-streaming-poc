# 18. El cliente avisa lo que pasa, y no escribe log

[English](0018-the-client-reports-what-happens.md) · [Português (Brasil)](0018-the-client-reports-what-happens.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Las bibliotecas no escriben log: es la decisión 12 del [plan](../plan-1.0.es-419.md). Pero un cliente que pierde la conexión y lo intenta de nuevo durante una hora, en silencio, se ve igual que uno que no tiene nada que hacer.

## Opciones

- **Devolver un evento y dejar que quien usa llame de nuevo.** Entonces quien usa escribe el loop.
- **Una cola de eventos** que quien usa lee. Necesita un hilo o un límite.
- **Un segundo método del trait**, que el cliente llama en cada evento.

## Decisión

El trait de la [decisión 17](0017-the-function-says-how-far-it-saved.es-419.md) tiene un segundo método, que recibe cada evento como un valor con tipo: conectó, perdió la conexión y por qué, un código de error del broker y en qué pedido, una cuota y su `throttle_time_ms`, la función pidió intentar de nuevo, y se está deteniendo. Cada nuevo intento tiene su evento, con su número y cuánto va a esperar el cliente antes, así que ninguna espera queda en silencio.

El método no devuelve nada, y su contrato dice que no cambia lo que está guardado. El fin del cliente es lo que devuelve la llamada, con el motivo y el offset. También es un evento, desde la [decisión 26](0026-the-loop-tries-again-tells-and-ends.es-419.md), que corrige esta.

## Consecuencias

- Un log que falla no detiene al cliente ni pierde un record.
- Un método que nunca termina igual detiene todo, y ninguna prueba formal lo impide.
- El consumer de la Fase 5 decide qué se vuelve línea de log. Ningún evento lleva el contenido de un record.
