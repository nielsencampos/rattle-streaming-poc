# 4. El protocolo extendido, sin COPY

[English](0004-extended-protocol-without-copy.md) · [Português (Brasil)](0004-extended-protocol-without-copy.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El consumer escribe lotes pequeños: el 23/12/2026, el feed del último día tenía 245 eventos. Cada lote es un upsert, y los valores vienen de afuera.

## Opciones

- **Consultas simples.** Un mensaje con todo el SQL, así que habría que escapar cada valor dentro del texto.
- **El protocolo extendido.** El SQL y los valores viajan separados: Parse, Bind, Execute y Sync.
- **COPY.** La forma más rápida de cargar, pero no tiene `ON CONFLICT`: necesitaría una tabla temporal y un segundo comando.

## Decisión

El protocolo extendido, versión 3.0, y sin COPY. Los enteros y las fechas van en formato binario, así que nada tiene que convertir un número en texto. El SQL es una constante en el programa.

## Consecuencias

- Un valor con comillas y punto y coma es solo un valor. Una prueba lo muestra.
- Después de un error, el servidor ignora todo hasta el Sync. La máquina de estados de la sesión tiene que saberlo, y eso se prueba.
- ErrorResponse, NoticeResponse y ParameterStatus se manejan en cualquier punto en que el protocolo lo permita.
- Cargar millones de filas sería lento. Si ese día llega, COPY tendrá su propio ADR. Los ensayos de las Fases 5 y 6 cargaron 4,9 millones de `records` así, en menos de 20 minutos cada uno, y COPY no hizo falta.
