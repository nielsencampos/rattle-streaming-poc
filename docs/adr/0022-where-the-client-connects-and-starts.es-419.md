# 22. Dónde conecta el cliente, y por dónde empieza

[English](0022-where-the-client-connects-and-starts.md) · [Português (Brasil)](0022-where-the-client-connects-and-starts.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Metadata trae la dirección que el broker anuncia, y un cliente común sigue hacia ella. El nuestro solo conecta a `127.0.0.1`, y nuestro propio Compose anuncia `localhost`. Además, un cliente sin offset guardado tiene que empezar en algún lugar, y un valor por omisión equivocado pierde `records` o los repite.

## Opciones

- **La dirección:** seguirla, lo que exige nombres y DNS; rechazar cualquiera que no sea `127.0.0.1`, lo que rechazaría nuestro propio Kafka; o quedarse en la conexión que ya funciona.
- **El comienzo:** un valor por omisión, como el `auto.offset.reset` de Kafka; o una elección que quien usa tiene que escribir.

## Decisión

- El cliente se queda en `127.0.0.1` y en el puerto que recibió. La dirección anunciada va en un evento y no se usa.
- Con más de un broker, o si el líder de la partición no es el único que existe, el cliente se detiene con un error: Metadata v4 no dice cuál de ellos está del otro lado de la conexión. Los códigos de error de Metadata van primero: un broker que se está deteniendo da el error 5 y el líder -1, y entonces el cliente lo intenta de nuevo ([decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md)).
- Quien usa elige `At(offset)` o `Earliest`, sin valor por omisión. No existe "el más reciente", que salta `records` en silencio.
- `Earliest` le pregunta a ListOffsets una vez, y de ahí en adelante el cliente sigue su propio offset. Sirve para cuando todavía no hay nada guardado ([decisión 5](0005-the-offset-lives-with-the-data.es-419.md)).

## Consecuencias

- Un clúster con más de un broker necesita una nueva decisión.
- Sin ningún broker y sin error, el cliente lo intenta de nuevo ([decisión 52](0052-no-broker-and-no-error.es-419.md)).
- **Un punto ciego:** si el tópico se borra y se hace de nuevo, y pasa del offset guardado, el cliente sigue desde ahí y pierde lo que vino antes. Metadata v4 no trae la identidad del tópico, así que nada lo muestra. Si el tópico nuevo todavía es más corto, el error 1 detiene al cliente.
- **Lo mismo pasa si Kafka pierde el final del log,** como en un corte de energía, y el log después crece más allá del offset guardado. Los `records` que vinieron en lugar de los perdidos nunca se entregan.
- Un Kafka 4.4.0 real mostró los dos, tres veces cada uno. Un tópico hecho de nuevo, con el offset guardado en 5 y 8 `records` nuevos: solo vinieron los del 5, el 6 y el 7, sin ningún aviso. Un log cortado de 10 `records` a 8, y después 4 más: el cliente siguió desde el 10, y los nuevos del 8 y el 9 nunca vinieron. Mientras el log era más corto que el offset guardado, el error 1 detuvo al cliente. El log se cortó a mano, con Kafka muerto. No fue un corte de energía de verdad.
- **Para la Fase 5:** el offset está en PostgreSQL ([decisión 5](0005-the-offset-lives-with-the-data.es-419.md)), así que puede sobrevivir a un Kafka que se hizo de nuevo. La [decisión 41](0041-the-consumer-recognizes-the-log.es-419.md) dice qué hace el consumer con esto.
