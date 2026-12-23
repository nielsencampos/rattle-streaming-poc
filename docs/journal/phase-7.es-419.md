# Diario de la Fase 7: entrega

[English](phase-7.md) · [Português (Brasil)](phase-7.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó y cómo se resolvió. Esta fase todavía no está abierta: solo se adelantó el sitio, para que el diario se pueda leer mientras el trabajo avanza.

## El sitio

23/12/2026. El trabajo lo hace un asistente de IA.

**Qué se intentó.** El sitio de Dummy User Manager, solo con lo que sirve aquí, y después la versión más nueva de cada paquete. Los textos se quedan donde están, y un script arma las páginas ([decisión 9](../adr/0009-a-site-made-from-the-texts-where-they-are.es-419.md)).

**Qué funcionó a la primera.** Todas las páginas se armaron y los 18 diagramas se dibujaron, sin cambiar ningún texto.

**Qué se trabó y cómo se resolvió.**

- **Un contorno negro en una página oscura.** La serpiente perdía la forma, y las líneas del cascabel desaparecían. En el tema oscuro, ahora tiene una línea blanca fina alrededor.
- **Dos reglas que no cabían juntas.** La verificación del sitio tenía que estar en `scripts/`, y nada en `python/` podía cambiar. Pero los tests, su cobertura y la lista de paquetes están en `python/`. El mantenedor eligió una excepción pequeña, solo para las herramientas.
- **La cobertura no veía líneas que sí se habían ejecutado.** Playwright alterna entre tareas a su manera (greenlets), y la herramienta que cuenta las líneas se perdía. Una configuración le avisa que existen.
- **Seis alertas de seguridad.** Todas venían de `domutils`, que un paquete todavía pide en una versión antigua. Forzar una `css-select` más nueva, que usa la corregida, las llevó a cero.

**Qué es diferente de Dummy User Manager.** El menú tiene el diario cerca del principio, una página sin lugar propio va a "Más", y los avisos de GitHub se convierten en recuadros. El sitio se publica con cada merge, y no con cada versión.
