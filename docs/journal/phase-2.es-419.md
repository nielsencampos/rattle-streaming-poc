# Diario de la Fase 2: el codec de Kafka

[English](phase-2.md) · [Português (Brasil)](phase-2.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en la mini PC del mantenedor, donde se construyó el compilador de Rattle en la Fase 0. Así que los tiempos son de esa máquina. Las líneas y los tiempos de cada módulo están en las [métricas](../metrics.es-419.md).

## Antes del primer pull request

23/12/2026. Las verificaciones vinieron primero, sin cambiar nada en el proyecto.

- **El compilador es el de la Fase 0.** Su SHA-256 sigue siendo `f33002fb…5747e0`, y `~/rattle` está en el commit fijado, sin ningún cambio.
- **Faltaba Bazel.** La mini PC construyó el compilador con Cargo, como lo hace el bootstrap, y la Fase 0 probó `here` en el contenedor. Así que esta máquina nunca tuvo Bazel. Con la aprobación del mantenedor, el Bazel 9.3.1 oficial, la versión de `rattle/.bazelversion`, fue a `~/.local/bin`, verificado por el SHA-256 de su release.
- **La primera prueba de `here` aquí llevó 5 min 41 s,** con la caché vacía. Casi todo fue la biblioteca: solo el teorema de `core` llevó unos 4 minutos. La prueba de `here` en sí lleva segundos. Bazel descargó el Rust que fija Rattle, unos 800 MB, y no compiló nada con él: las reglas usan el compilador de `~/rattle` tal como está.
- **Faltaba el Python del proyecto.** El `.python-version` pide 3.13.18, y el uv de esta máquina, 0.12.23, no conoce esa versión. El CI usa uv 0.14.0. Las verificaciones locales corrieron con Python 3.13.16, que el `pyproject.toml` acepta, y el CI verifica con 3.13.18.

## Pull request 1: un comando para las pruebas

23/12/2026.

**Qué se hizo.** `scripts/check_rattle.sh` prueba todo lo que hay en `rattle/` y escribe el resumen para pegar en un pull request. Antes de Bazel, verifica que el compilador y el commit de Rattle sean los fijados. `scripts/scan_rattle.py` busca lo que una prueba terminada no puede tener: un hueco, un axioma, `sorry`, o una prueba saltada. No necesita el compilador, así que el CI también lo corre. Las dos skills de revisión ahora saben qué buscar en Rattle.

**Qué se trabó, y cómo se resolvió.**

- **Con la caché, el resumen no decía nada.** El primer resumen no tenía la línea de Bazel, y el script fallaba sin mensaje. Bazel escribe `1 process` cuando nada corrió, y el script buscaba `processes`. Ahora el resumen dice cuántas acciones corrieron, y que Bazel reutiliza el resultado de una acción cuyas entradas no cambiaron.
- **Los tipos de los objetivos tienen otros nombres.** Un `rattle_binary` es una `_binary rule` para `bazel query`, y cada crate también crea objetivos `.dev` y `.tests`. La lista de objetivos del resumen deja esos dos afuera.

**Roto a propósito.** `here` se cambió para salir con 0 con cualquier respuesta. El script falló en 2 segundos, con el error de la prueba, y el archivo volvió a ser lo que era.
