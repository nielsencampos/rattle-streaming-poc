# 14. Un lector que dice por qué, y varints que rechazan bits de más

[English](0014-a-reader-that-says-why.md) · [Português (Brasil)](0014-a-reader-that-says-why.pt-BR.md) · **Español (Latinoamérica)**

**Propuesta**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Todo mensaje de Kafka se lee de bytes que vinieron de la red. Las pruebas tienen que decir que un decodificador termina, nunca entra en pánico y nunca lee después del final, sean cuales sean los bytes, y que un tamaño que viene de la red no lo hace pedir memoria. El codec no escribe log, pero el consumer de la Fase 5 sí, así que un error tiene que decir qué salió mal. `rattle/wire` es la base sobre la que está el codec, así que cambiar su forma después es difícil.

## Opciones

- **Una struct de lector con una posición.** Cada función necesita un invariante sobre la posición, y las pruebas hablan de índices.
- **Una función por valor sobre `&mut &[u8]`**, que avanza el slice más allá de lo que leyó. El ejemplo de zlib de Rattle lee de la misma forma, y su biblioteca prueba `split_first_chunk` y `split_at_checked`. Puede devolver un `Option`, o un `Result` con un tipo de error.
- **En los varints, el comportamiento exacto de Kafka**, que descarta los bits por encima de 32 o 64 en el último byte, o **rechazar esos bits**.

## Decisión

- Cada lector recibe `&mut &[u8]` y devuelve `Result<T, Error>`. Su contrato es un parser en AnTT: `result leaving input.new ≡ spec input.old`, así que la especificación también dice qué error viene, con qué valores.
- `Error` tiene un caso para cada falla: `Short` con los bytes pedidos y los que quedaban, `VarintTooLong`, y `VarintTooLarge` con los bits. Ningún caso dice solo "inválido". Quien llama sabe dónde empezó su entrada, así que agrega la posición, y el codec agrega el campo.
- `read_bytes` devuelve una parte de la entrada y no copia nada. Un tamaño que viene de la red mayor que lo que queda es `Short`, y no cuesta memoria.
- Cada escritor agrega a un `Vec<u8>`, que crece según lo necesita, así que no hay un final que pasar. Los pedidos son pequeños.
- Un varint con bits por encima de 32 (64 en un varlong) se rechaza. Ningún valor que Kafka escribe los tiene, así que esto solo rechaza bytes que ningún Kafka envía.
- Las idas y vueltas son lemas en `rattle/wire/lemmas/`, para que el codec pueda usarlos.

## Consecuencias

- Los contratos de `wire` no necesitaron ninguna respuesta a mano, con `Option` y después con `Error`. El tactic por defecto los prueba, con tres lemas más.
- El codec convierte un error de `wire` en uno propio, con la posición y el campo, como un CRC esperado y uno calculado.
- Nuestro decodificador rechaza algunas secuencias de bytes que el decodificador del propio Kafka acepta. Una prueba muestra una de ellas.
- Un escritor puede quedarse sin memoria, como cualquier `Vec`, y nada prueba lo contrario.
