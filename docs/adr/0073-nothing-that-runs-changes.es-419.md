# 73. Nada de lo que corre cambia en la Fase 7

[English](0073-nothing-that-runs-changes.md) · [Português (Brasil)](0073-nothing-that-runs-changes.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 29/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La Fase 7 mide los tres consumers y cuenta la historia del proyecto. Los dos ensayos pasaron, las imágenes son públicas, y la auditoría del fin de la Fase 6 no encontró nada en los consumers ni en los servidores que tenga que cambiar. Cualquier cambio ahora pediría imágenes nuevas, pruebas formales nuevas u otro ensayo.

Pero el plan todavía pedía código nuevo: un comando para las nueve ejecuciones, un notebook con la API del USGS, la medición aparte de la lectura y la decodificación, y un artículo en LaTeX. También pedía un PostgreSQL nuevo en cada ciclo.

## Opciones

- **Cambiar solo los scripts y los notebooks.** Los programas quedarían iguales, pero cada cambio necesita sus pruebas y sus revisiones.
- **No cambiar nada de lo que corre,** y sacar del plan lo que necesita código nuevo.

## Decisión

**La segunda.** El código, las pruebas y las imágenes quedan como están en la `v0.4.0`. Si una revisión encuentra un defecto en ellos, va al diario y al responsable del proyecto, y no se corrige. Solo dos cosas que no son texto pueden cambiar: el número de la versión, en `pyproject.toml` y `uv.lock`, y las palabras en las que se equivocan las verificaciones de los textos, en `scripts/text_check.toml` y, para codespell, en `pyproject.toml`. Desde el 29/12/2026, el menú del sitio también puede cambiar, por decisión del responsable del proyecto, para que el informe y el artículo tengan un lugar en él. Por otra decisión del mismo día, hay un notebook nuevo, `notebooks/measurements-phase-7.ipynb`. Solo lee los números en bruto y las tablas que dejaron las nueve ejecuciones, y hace los gráficos del artículo.

**Las nueve ejecuciones usan un solo PostgreSQL,** con una base de datos y nueve esquemas, para que el SQL pueda comparar sus filas. También usan un solo Kafka, con el tópico llenado una vez. `scripts/rehearse.py` hace un ciclo, siempre en el mismo orden, y crea un PostgreSQL nuevo cada vez. Así que un programa corto, fuera del repositorio, usa sus funciones sin cambiarlas, y el informe muestra su texto.

**Solo corren las imágenes públicas,** por sus digests. Todas se descargan antes de la primera ejecución.

**Los servidores MCP no se miden de nuevo.** El informe muestra los resultados del ensayo de la Fase 6, que pasó.

**Fuera del plan:** el notebook con la API del USGS, la medición aparte de la lectura y la decodificación, y LaTeX con su PDF. El artículo es un archivo Markdown.

## Consecuencias

- Los números son de las mismas imágenes que cualquiera puede descargar.
- Solo la primera de las nueve ejecuciones, `go_1`, tiene un PostgreSQL nuevo. En los dos ensayos, la primera ejecución en un PostgreSQL nuevo escribió el doble en el disco. Con un PostgreSQL nuevo en cada ciclo, cada programa habría sido el primero una vez. El informe muestra los tres números de cada programa, con esta advertencia.
- Si solo `go_1` escribe el doble, eso apunta al PostgreSQL nuevo, o a cómo se cuentan sus escrituras, y no al programa. No dice la causa. **Respondido el 29/12/2026:** la mayor parte está en la cuenta ([diario](../journal/phase-7.es-419.md#las-nueve-ejecuciones)).
- Los defectos que la Fase 6 [dejó como están](../journal/phase-6.es-419.md#el-final-de-la-fase) siguen ahí.
- Nadie revisa las tablas con la API del USGS, y nadie sabe cuánto del tiempo es lectura y decodificación. El informe dice las dos cosas.
- Por qué un lote de Rattle tarda más, una [pregunta de la Fase 5](../journal/phase-5.es-419.md#preguntas-para-la-fase-7), queda con una sospecha y ninguna medición.
- El programa corto no tiene pruebas propias en el CI. Corre primero con una carga pequeña.
