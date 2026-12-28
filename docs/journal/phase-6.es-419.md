# Diario de la Fase 6: los servidores MCP

[English](phase-6.md) · [Português (Brasil)](phase-6.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

28/12/2026, en un contenedor en la nube con 4 núcleos, Docker y sin el compilador de Rattle. Nada de esto fue demostrado.

**Las versiones del plan siguen valiendo.** `mcp` 2.4.1 y `modelcontextprotocol/go-sdk` 1.9.1 son las últimas estables. Se escribió un servidor con una tool con cada una, y recibió las mismas líneas por la entrada estándar. El de Python corrió en Python 3.15.3.

**El protocolo tiene dos formas.** La versión 2026-07-28 no tiene intercambio de apertura: cada pedido dice su versión. Las versiones hasta la 2025-11-25 empiezan con `initialize`. Las dos bibliotecas respondieron a las dos. Los tres servidores van a responder en la 2026-07-28 y en la 2025-11-25.

**Las dos bibliotecas no responden de la misma manera:**

| Qué se envió | Go | Python |
|---|---|---|
| Una tool que no existe | Un error del protocolo, `-32602` | Una respuesta de la tool, marcada como error |
| Una línea que no es JSON | Sale, con código 0 | No dice nada, y sigue |
| Varios pedidos en una línea | Los responde | No dice nada |
| Un error dentro de la tool | Su texto va al asistente | Solo va el nombre de la tool |

Python también aceptó el texto `"3"` como número. Así que cada servidor verifica los valores por su cuenta, y el contrato dice qué diferencias pueden quedar.

**Qué más se vio, solo leyendo:**

- El cliente de PostgreSQL en Rattle prepara una pregunta por conexión.
- El CI compara la carpeta `rattle/` entera con la imagen pública del consumer, así que hasta una carpeta que el consumer no usa pediría una imagen nueva.
- `tremor_mcp` puede tener 5 conexiones, y cada asistente abierto inicia un servidor propio.
- Ningún índice ayuda a una búsqueda por fecha o por magnitud.

El responsable del proyecto aprobó cinco decisiones: un [ensayo](../plan.es-419.md#un-ensayo-de-los-servidores-mcp) al final de la fase, las dos versiones del protocolo, una comparación de la imagen que deja fuera las carpetas nuevas, la región como una caja, y solo `earthquake` en los mayores y en los conteos. El [plan](../plan.es-419.md#tools-del-mcp) las tiene.

**No verificado:** qué versión del protocolo habla cada asistente, y cuánto tardan las consultas con el catálogo completo.
