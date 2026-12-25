# Diario de la Fase 5: el consumer

[English](phase-5.md) · [Português (Brasil)](phase-5.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

25/12/2026. Esta parte no se hizo en el mini PC del responsable del proyecto, sino en un contenedor en la nube con 4 núcleos y 15 GiB. Tiene Docker y no tiene el compilador de Rattle, así que nada de esto se demostró. Programas en Python le hicieron preguntas a un PostgreSQL 19.0 real y a Docker 29.10.2. Cada caso se ejecutó una vez, salvo donde el texto dice más.

**Lo que sorprendió:**

- **Un mensaje válido podía detener al consumer para siempre.** El formato permite un ID de hasta 32.767 bytes, y PostgreSQL rechaza uno de 2.800 en el índice. También rechaza horas extremas. Es la [decisión 39](../adr/0039-what-is-refused-and-what-stops.es-419.md).
- **Un lote grande podía no guardarse nunca.** 10.000 eventos en una transacción tardaron 10,02 s, por encima de cualquier límite que `docker stop` permite. Es la [decisión 40](../adr/0040-a-large-response-is-saved-in-parts.es-419.md).
- **Faltaba un índice.** Sin él, cada 1.000 eventos tardaban más que los 1.000 anteriores. Eso y un ID que vuelve solo son la [decisión 43](../adr/0043-an-old-id-points-to-the-current-one.es-419.md).

**La regla de los ID** se comparó con un modelo de unas 10 líneas, en 150 historias aleatorias. Ninguna fue diferente.

**Lo que salió mal:** el asistente le dijo al responsable del proyecto, de memoria, que `on-failure` no inicia un programa otra vez después de que el propio Docker se reinicia. La prueba mostró que sí. Está en la [decisión 44](../adr/0044-when-docker-starts-it-again.es-419.md).

**La cuestión de `libpq`.** La Fase 4 vio que entra en un servidor que no firma. Antes de que eso vaya al informe, el responsable del proyecto pidió verificar si hay que avisar a PostgreSQL. No hace falta: el código de `libpq` ya lo describe, y hay una opción que rechaza un servidor así. La [decisión 36](../adr/0036-only-a-server-that-signs.es-419.md) ahora lo dice.

| El servidor falso | `libpq` 18.7, por defecto | Con `require_auth=scram-sha-256` |
|---|---|---|
| Pide SCRAM, y omite la firma | Entra | Rechaza |
| Envía una firma incorrecta | Rechaza | Rechaza |
| No pide nada | Entra | Rechaza |

**No se intentó:** una computadora que se reinicia de verdad, la velocidad del programa en Rattle, y con qué frecuencia el USGS envía un ID sin los otros.

**Lo que encontró la revisión.** El primer texto de la [decisión 42](../adr/0042-after-not-known-read-the-offset.es-419.md) detendría el servicio del todo después de un reinicio en un mal momento, sin nadie más moviendo el offset. Se corrigió antes del pull request.

El responsable del proyecto aprobó las decisiones, que son los ADR 39 a 44.
