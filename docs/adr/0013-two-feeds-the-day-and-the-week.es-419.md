# 13. Dos feeds: el del día y el de la semana

[English](0013-two-feeds-the-day-and-the-week.md) · [Português (Brasil)](0013-two-feeds-the-day-and-the-week.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El USGS publica un terremoto en minutos y lo cambia durante días. En los 30 días antes del 23/12/2026, el último cambio llegó más de 1 hora después del evento en el 76,7 % de ellos, más de 24 horas en el 53,0 % y más de 7 días en el 20,0 %.

## Opciones

- **Solo la última hora o el último día.** Pequeño y rápido. La mayor parte de los cambios posteriores se perdería.
- **El último mes, cada minuto.** Pierde menos y descarga los mismos 10 000 eventos todo el tiempo.
- **La API de búsqueda,** que puede pedir solo lo que cambió. Un formato más de preguntas, con límites propios.
- **El último día cada minuto y la última semana cada hora.**

## Decisión

`all_day` cada 60 segundos y `all_week` cada hora. El primero trae lo nuevo, y el segundo, los cambios de los últimos días.

Una solicitud dice qué versión ya tenemos, y el USGS responde 304 si nada cambió. Nunca pedimos antes de lo que permite el caché de la respuesta. Cada solicitud tiene 30 segundos para cada etapa de la conexión. Después de un error, la espera empieza en 60 segundos y se duplica, hasta 15 minutos.

## Consecuencias

- Un cambio que llega más de 7 días después del evento se pierde. En la versión final, eso se acepta.
- La semana va primero cuando el programa arranca, ya que tiene las versiones más antiguas.
- Si el programa se detiene por menos de una semana, no se pierde ningún evento, pero sí se pueden perder las versiones intermedias.
- Un evento con un problema se registra en el log, se cuenta y se deja fuera, y los demás siguen. Un feed que no se puede leer es un error y se pide otra vez.
