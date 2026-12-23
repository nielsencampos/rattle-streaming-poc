# 6. Un evento puede cambiar de id

[English](0006-an-event-may-change-its-id.md) · [Português (Brasil)](0006-an-event-may-change-its-id.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El USGS dice que el `id` de un evento es el preferido en ese momento y puede cambiar. El campo `ids` los lista todos. El 23/12/2026, 1370 de los 10 820 eventos de los últimos 30 días tenían más de un id.

## Opciones

- **Ignorarlo.** El mismo terremoto aparecería otra vez en la tabla con cada cambio de id.
- **Un id propio.** Lo más correcto. Exige una segunda tabla y una fusión cuando dos ids resultan ser el mismo evento.
- **Marcar la fila anterior.** `superseded_by` dice qué id tomó su lugar.

## Decisión

Marcamos la fila anterior. El mensaje lleva los otros ids. En la misma transacción del upsert, la fila con el `updated_at` más reciente es la actual, y las demás apuntan a ella. Las consultas leen solo las filas sin `superseded_by`.

## Consecuencias

- No se borra nada, así que se puede ver el historial del cambio.
- Si el USGS vuelve al primer id, su fila vuelve a ser la actual.
- Si una versión antigua llega tarde, se guarda ya apuntando a la fila actual.
- Cada consulta debe dejar fuera las filas anteriores. Una vista lo hace, para que nadie lo olvide.
- El feed no avisa cuando un evento fue eliminado. En la v1.0, un evento eliminado sigue en la tabla.
