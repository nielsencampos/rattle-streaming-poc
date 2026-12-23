# Diario de la Fase 1: infraestructura y producer

[English](phase-1.md) · [Português (Brasil)](phase-1.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. El trabajo lo hace un asistente de IA, así que los tiempos son los suyos, en una máquina en la nube.

## Pull request 1: la base

23/12/2026. Cerca de 7 minutos desde la aprobación hasta el pull request.

**Qué se intentó.** Las verificaciones de texto de Dummy User Manager, primero como estaban, en los docs que ya existían. Después, las mismas verificaciones adaptadas, la verificación de los docs, el proyecto de Python, el CI y las dos skills de revisión.

**Qué se trabó y cómo se resolvió.**

- **Se rechazaron textos correctos.** Sin ningún cambio, los scripts dieron 176 avisos en 29 docs. Todos eran términos técnicos, nombres o falsas alarmas, así que ningún texto existente tuvo que cambiar. Los términos ahora están en `scripts/text_check.toml`.
- **Un dibujo se leyó como prosa.** El árbol de carpetas del plan dio 17 avisos sobre espacios. Dummy User Manager revisa sus bloques `text` porque uno de ellos es un prompt. Aquí ninguno lo es, así que todo bloque de código queda fuera.
- **El artículo antes de un fragmento de código.** En inglés, depende del sonido de la palabra siguiente, y LanguageTool no sabe cómo suena el código. El script omite esa regla solo cuando hay código justo después.
- **El plan solo existía en inglés.** El responsable del proyecto eligió traducirlo. Las tres versiones tienen el mismo SQL, y nada impedía que una de ellas envejeciera. Por eso, la verificación de los docs ahora también compara el código, no solo los títulos y las tablas.
- **Tres puntos ciegos.** codespell omite las carpetas ocultas de forma predeterminada, así que no leía `.github/` ni `.claude/`. La verificación de los docs se perdía después de un bloque de código en un lenguaje como `c++`. También aceptaba un enlace roto que tuviera título. Todos se encontraron en la revisión, y los dos últimos tienen pruebas.

**Qué es diferente de Dummy User Manager.** mypy en lugar de Pyright, como pide el plan. Nada de pre-commit, ya que el CI corre las mismas verificaciones. Una regla de Ruff rechaza un archivo, una clase o una función sin docstring.
