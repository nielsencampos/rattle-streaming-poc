# 70. Qué error de MCP viene primero, en Rattle

[English](0070-which-error-comes-first.md) · [Português (Brasil)](0070-which-error-comes-first.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una línea puede estar mal de más de una manera, y recibe un solo error. El [contrato](../mcp.es-419.md) dice los códigos, pero no cuál viene primero. Las bibliotecas oficiales no coinciden: con una versión que nadie habla y sin `clientCapabilities`, Go responde `-32022` y Python `-32602`. Antes de `initialize`, Go responde `-32600` y Python `-32602`.

El servidor en Rattle no tiene una biblioteca que elija por él. Su especificación necesita una respuesta para cada línea, o no hay nada que probar.

## Opciones

- **Copiar una de las dos bibliotecas.** Entonces la especificación es lo que hace un programa de otros, con sus accidentes: la de Go cambia `1.5` por `1` en el `id`.
- **Dejar el orden abierto.** Entonces una prueba acepta cualquiera de los errores, y dice menos.
- **Un solo orden, el nuestro.** Cada paso solo mira lo que los anteriores encontraron bueno.

## Decisión

**Una línea sin un `id` bueno, o sin `method`, no recibe respuesta.** Un `id` bueno es un texto, o un número entero de cualquier tamaño, escrito solo con dígitos y tal vez un signo menos. `null`, `1.5`, `1.0` y `1e2` no son buenos, y una llamada con uno de ellos no se ejecuta. Una línea que no es JSON tampoco recibe respuesta.

**Para todas las demás, el primero de estos errores:**

| Paso | Error | Cuándo |
|---|---|---|
| 1 | `-32600` | No es un pedido de JSON-RPC 2.0: otro `jsonrpc`, o un `method` que no es un texto |
| 2 | `-32022` | Su `_meta` pide una versión que el servidor no habla |
| 3 | `-32602` | Su `_meta` no es un objeto, su versión no es un texto, o es de `2026-07-28` sin un objeto en `io.modelcontextprotocol/clientCapabilities` |
| 4 | `-32601` | Su versión no tiene ese método |
| 5 | `-32600` | Es `tools/list` o `tools/call` de `2025-11-25`, y no llegó un `initialize` |
| 6 | `-32602` | Su `params` no es un objeto, o no tiene lo que necesita el método |

**Un pedido sin versión es de `2025-11-25`,** y uno que dice esa versión también. Si `params` no es un objeto, no hay versión en él: el error es el del paso 6, después de los errores de los pasos 4 y 5.

**Un `initialize` bueno tiene un texto en `protocolVersion`,** y cualquier texto sirve: la respuesta ofrece `2025-11-25`. Sin él, el error es `-32602`, y la conversación no empieza. El resto no se usa, así que no se le exige nada. Un segundo `initialize` recibe la misma respuesta.

**Si la conversación empezó solo le importa a `2025-11-25`.** Un pedido de `2026-07-28` se acepta antes y después de un `initialize`. Go también lo hace así, y Python lo rechaza después de uno.

**`null` es lo mismo que nada,** también en `arguments`. La biblioteca no sabe qué herramientas existen: entrega el nombre, y el servidor dice si hay una.

Este orden es solo del servidor en Rattle. No está en el contrato, porque los otros dos son diferentes de él y entre sí.

## Consecuencias

- Probado: cada línea recibe la decisión de su fila en la tabla, ninguna línea tiene dos, y una línea que no es JSON no recibe nada. Lo que entrega una llamada es lo que dice la línea. La conversación solo empieza con un `initialize` bueno. `decide` nunca entra en pánico, y siempre termina.
- Solo comprobado con tests: que los nombres de la tabla son los del protocolo. Si la tabla y el programa tuvieran el mismo nombre equivocado, la prueba formal pasaría, y las líneas de los clientes oficiales no.
- La comparación de los servidores solo tiene casos en los que los tres coinciden. Ahora tiene un pedido sin `clientCapabilities`.
- El servidor corta la entrada en líneas y limita su tamaño. La biblioteca no.
