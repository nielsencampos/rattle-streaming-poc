# 64. PostgreSQL escribe la respuesta

[English](0064-postgresql-writes-the-answer.md) · [Português (Brasil)](0064-postgresql-writes-the-answer.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Tres servidores MCP responden a las mismas preguntas, y el [plan](../plan.es-419.md#un-ensayo-de-los-servidores-mcp) compara sus respuestas. Cada respuesta es un texto JSON con fechas, decimales y nombres de lugares. Cada lenguaje escribe eso a su manera: el JSON de Go, por ejemplo, siempre cambia el carácter U+2028, y el de Python no. El de Rattle, además, tendría que leer los decimales y las fechas de PostgreSQL, y escribirlos.

Las consultas se midieron con el catálogo entero del USGS, 4.762.990 eventos, en un contenedor con 4 núcleos. No hay índice por fecha ni por magnitud.

## Opciones

- **Cada servidor lee las columnas y escribe el JSON.** Tres programas pueden diferir en cada detalle, y Rattle tiene más que probar.
- **Cada servidor tiene su propio SQL, y PostgreSQL escribe el JSON.**
- **Los tres envían el mismo SQL, y PostgreSQL escribe el JSON.**
- **Un índice por fecha, y otro por magnitud,** para responder más rápido.

## Decisión

**Los tres envían el mismo SQL, el de `testdata/mcp-v1/queries/`, y PostgreSQL responde con un solo texto,** que va al asistente tal como vino. Cada programa tiene el SQL en su propio código, y un test lo compara con el archivo, como en la [decisión 58](0058-one-command-for-the-rule-of-the-ids.es-419.md).

**No hay índice nuevo.** Estos son los tiempos, en milisegundos, del SQL final:

| Pregunta | Sola | Cinco al mismo tiempo, la más lenta |
|---|---|---|
| Un evento, o sus revisiones | menos de 2 | - |
| Búsqueda en un mes | 145 | - |
| Búsqueda en un año | - | 1.120 |
| Búsqueda en todo | 700 | 4.490 |
| Los más grandes de todos los tiempos | 335 | 1.760 |
| Conteo por día, en un año | 155 | - |
| Conteo por magnitud, de todos los tiempos | 525 | 3.740 |
| Registros rechazados | 50 | - |
| Qué tan recientes son los datos | 230 | 1.590 |

El límite es de 5 segundos. Un índice haría más rápidas algunas de ellas, y más lento cada evento que guarda el consumer.

**Tres cosas en el SQL están ahí por el tiempo.** El primer borrador de la búsqueda tardaba 2 segundos, y cinco de ellas al mismo tiempo pasaban el límite:

- Un límite que llega como texto está dentro de un `SELECT`, para que PostgreSQL lo lea una vez, y no en cada fila.
- La lista es `MATERIALIZED`. Se usa dos veces, y PostgreSQL ejecutaba la búsqueda entera dos veces.
- Solo los ID se ponen en orden. Las otras columnas vienen después.

**Cada consulta empieza con `SELECT`,** porque el cliente en Rattle no acepta otra como pregunta ([decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md)). Un `WITH` va adentro, donde PostgreSQL rechaza uno que escribe.

Un `WITH` afuera, antes del `SELECT`, sería más fácil de leer, y da las mismas respuestas en el mismo tiempo. Pero el cliente tendría que aceptar una pregunta que empieza con `WITH`, y una de esas puede cambiar filas:

```sql
WITH changed AS (UPDATE earthquakes SET place = '' RETURNING *) SELECT * FROM changed
```

- **Para `tremor_mcp`,** PostgreSQL igual la rechazaría: ese usuario solo puede leer.
- **Para el consumer en Rattle,** no. Usa el mismo cliente, y su usuario puede insertar y actualizar. Lo que el cliente rechaza es la única barrera ahí.
- **Dentro de un `SELECT`,** PostgreSQL rechaza un `WITH` que escribe, para cualquier usuario.

El precio es un nivel más de sangría. Esto no cierra todo: un `SELECT` todavía puede llamar a una función que escribe (decisión 35).

## Consecuencias

- Los servidores no se verifican entre sí en el SQL: un error en él está en los tres. `cases.json` tiene las respuestas sobre filas hechas para eso, y el ensayo compara con SQL escrito aparte.
- La parte de Rattle que escribe JSON sigue siendo necesaria: el texto de PostgreSQL va dentro de otro JSON, el del protocolo.
- Los ejemplos también se pusieron a prueba: cada consulta se rompió en un punto, 60 veces en total, y las respuestas de `cases.json` notaron todas.
- Por probar en Rattle: el único SQL que sale es el que está escrito en el programa, y los valores van separados de él. Lo que responde PostgreSQL solo se testea.
- La búsqueda en todo, cinco a la vez, queda cerca del límite. En una máquina más lenta puede pasarlo, y entonces el asistente recibe una frase que pide menos.
- **No verificado:** una tabla en la que el consumer está escribiendo, y datos que no están en la memoria, con este SQL final. La mini PC se verificó después, en el [ensayo](../journal/phase-6.es-419.md#el-ensayo-los-servidores-sin-ia).
