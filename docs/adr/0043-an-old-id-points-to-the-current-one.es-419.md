# 43. Un ID viejo siempre apunta al actual

[English](0043-an-old-id-points-to-the-current-one.md) · [Português (Brasil)](0043-an-old-id-points-to-the-current-one.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

La [decisión 6](0006-an-event-may-change-its-id.es-419.md) pone una marca en la fila de un ID viejo con el ID que tomó su lugar. Solo mira los ID del mensaje. Si A se convierte en B, y después A vuelve en un mensaje que no menciona a B, las dos filas serían actuales, y el mismo terremoto aparecería dos veces. Un PostgreSQL 19 real lo mostró.

Tampoco decía qué pasa cuando dos versiones tienen el mismo `updated_at`.

## Opciones

- **Aceptarlo.** No sabemos con qué frecuencia pasa.
- **Una tabla de grupos de ID.** La más correcta, y una tabla más con sus propias reglas.
- **Seguir los punteros que ya están ahí.**

## Decisión

El grupo de un mensaje es su `event_id`, sus otros ID, las filas a las que ellos apuntan, y las filas que apuntan a cualquiera de ellos. En el grupo, la fila con el `updated_at` más reciente es la actual, y todas las demás apuntan directo a ella. En un empate, gana el ID menor, byte por byte.

Es un comando para cada evento, después del que escribe su fila, en la misma transacción.

La migración de la Fase 5 crea un índice en `superseded_by`, solo para las filas que tienen un valor ahí.

## Consecuencias

- Ningún puntero va a una fila que también apunta a otra. Por eso, un paso alcanza para encontrar todo el grupo, por larga que sea la historia.
- El resultado no depende de qué fila llegó primero. En 150 historias aleatorias, con 6 ID y 12 mensajes cada una, siempre fue igual al de un modelo simple en Python.
- Un ID que un mensaje menciona, y que todavía no tiene fila, no se recuerda. Si llega después en un mensaje que no menciona ningún otro, es un evento separado. El USGS suele enviar todos los ID cada vez.
- Sin el índice, el tiempo de cada 1.000 eventos creció de 0,26 a 0,78 s en los primeros 6.000. Con él, quedó entre 0,21 y 0,26 s. Fue una sola ejecución, con un cliente en Python.
- Nada de esto está demostrado: es SQL. Los tests repiten las historias aleatorias.
