# 71. Las respuestas de MCP se especifican por lo que encuentra quien lee

[English](0071-an-answer-is-what-a-reader-finds.md) · [Português (Brasil)](0071-an-answer-is-what-a-reader-finds.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Después de decir qué pide una línea ([decisión 70](0070-which-error-comes-first.es-419.md)), `rattle/tremor_mcp` escribe la respuesta. Las dos versiones del protocolo piden cosas diferentes. En el código de las bibliotecas oficiales, `2026-07-28` necesita `resultType` en todo resultado, y `ttlMs` y `cacheScope` en los de `server/discover` y `tools/list`. En `2025-11-25`, ninguno de ellos existe.

La respuesta tiene muchas palabras fijas, así que es fácil que la especificación sea una copia del programa, y entonces no prueba nada.

## Opciones

- **La especificación da el valor completo,** en el orden del programa. Es corta, y es otra vez el programa.
- **Dice qué encuentra quien lee en cada nombre, y qué nombres hay.** Nada en ella dice cómo se arma el valor.

## Decisión

**La segunda,** en `specs/Answers.antt`. La lista de nombres es exacta, así que no sale nada más, y una respuesta nunca tiene un resultado y un error.

**Todo lo que el servidor dice de sí mismo viene de quien usa la biblioteca:** el nombre, la versión, las instrucciones y las herramientas. La biblioteca no revisa las herramientas.

**Lo que elige la biblioteca:**

| Qué | Elección | Por qué |
|---|---|---|
| `ttlMs` y `cacheScope` | `0` y `private` | Nadie guarda una respuesta vieja. La biblioteca de Python hace lo mismo |
| `supportedVersions`, y `supported` de `-32022` | Las dos versiones | Son las que responde el servidor |
| `serverInfo` en `_meta` | En todo resultado de `2026-07-28` | El protocolo dice que los servidores deberían |
| `isError` | Solo cuando es un error de la herramienta | Como dice el contrato |
| El mensaje de un error | Una frase fija para cada motivo | No repite nada del pedido. Solo `requested`, en `-32022`, lo hace, porque el protocolo lo pide |

**El servidor dice que una herramienta no existe, y la biblioteca escribe el error,** con `no_such_tool`.

## Consecuencias

- Probado: toda respuesta tiene el `id` de su pedido, y una línea sin un `id` bueno nunca recibe una. El código de cada error es el de la decisión 70. Quien lee la respuesta de una herramienta encuentra los mismos bytes que entregó el servidor. Cada respuesta es una línea de JSON, sin ningún byte por debajo de 32.
- Solo comprobado con tests: que los nombres de los campos son los del protocolo. La prueba formal no vería el mismo nombre equivocado en el programa y en la especificación. Los modelos oficiales de Python, y las respuestas de nuestros servidores en Python y Go, sí.
- `-32603`, para un error que nadie esperaba, no está aquí: la biblioteca no tiene ese caso. El servidor en Rattle no necesita uno ([contrato](../mcp.es-419.md)).
