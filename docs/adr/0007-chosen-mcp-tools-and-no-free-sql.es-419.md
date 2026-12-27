# 7. Tools de MCP elegidas, y nada de SQL libre

[English](0007-chosen-mcp-tools-and-no-free-sql.md) · [Português (Brasil)](0007-chosen-mcp-tools-and-no-free-sql.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los asistentes de IA harán preguntas sobre los terremotos por medio de un servidor MCP. La cuestión es cuánta libertad reciben.

## Opciones

- **El servidor en Rattle.** Exigiría JSON-RPC y un parser de JSON completo, con poco que valga la pena probar.
- **Una tool que ejecuta cualquier SQL.** Responde a todo. También deja que el modelo escriba consultas pesadas y entienda mal las columnas.
- **Pocas tools, cada una con un propósito.**

## Decisión

Un servidor en Python con el SDK oficial, `mcp` 2.4.1, y siete tools solo de lectura: búsqueda, mayores, un evento, revisiones, conteos, eventos rechazados y qué tan recientes son los datos. No hay SQL libre. El usuario de la base de datos solo puede hacer SELECT, con límite de tiempo, y no ve `consumer_offsets`.

El [plan](../plan.es-419.md) cambió una parte de esto: la Fase 6 hace tres servidores con las mismas tools, en Rattle, Python y Go, y escribe las decisiones del de Rattle. Las tools, y nada de SQL libre, quedan como están aquí.

## Consecuencias

- El usuario de la base de datos es la protección real. Las tools solo hacen cómodo el uso.
- Cada parámetro se valida, y cada lista tiene un tamaño máximo.
- Una pregunta fuera de las siete tools queda sin respuesta hasta que alguien agregue una tool.
- Los nombres de lugares vienen de afuera. Son datos, nunca instrucciones, y las descripciones de las tools lo dicen.
