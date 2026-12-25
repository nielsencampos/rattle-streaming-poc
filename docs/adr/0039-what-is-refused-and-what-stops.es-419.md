# 39. Qué se rechaza, y qué detiene al consumer

[English](0039-what-is-refused-and-what-stops.md) · [Português (Brasil)](0039-what-is-refused-and-what-stops.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El validador puede rechazar un evento, y [el formato del mensaje](../message-format.es-419.md) dice qué bytes rechaza un decodificador. Nada decía cuáles de ellos van a `rejected_events` y cuáles detienen al consumer. La diferencia importa: una causa de parada se repite en cada inicio, y lo que PostgreSQL rechaza también lo detiene, por la [decisión 30](0030-which-errors-of-postgresql-pass.es-419.md).

Un PostgreSQL 19 real respondió, una vez para cada caso, qué hace con valores que el mensaje permite:

| Valor | Respuesta |
|---|---|
| Un ID de 2.600 bytes aleatorios | Guardado |
| Un ID de 2.800 bytes aleatorios | Error `54000`: no cabe en el índice |
| La mayor hora de 64 bits | Error `22008`: fuera del intervalo |

El mensaje también puede venir sin profundidad, y la columna no acepta eso. Y un record puede venir de Kafka sin hora, mientras que `published_at` no puede ser nulo ([decisión 23](0023-what-the-client-checks-and-hands-over.es-419.md)).

## Opciones

- **Detenerse ante cualquier cosa extraña.** Un mensaje malo retiene a todos los demás.
- **Rechazar todo lo extraño, y seguir.** Con una versión nueva del mensaje, todos los eventos serían rechazados hasta que alguien mirara.
- **Detenerse solo ante lo que los próximos mensajes también van a tener.**
- **Para un record sin hora:** la hora del consumer en su lugar; una columna que puede ser nula; o rechazarlo.

## Decisión

**Una versión desconocida detiene al consumer.** Es un mensaje que escribió un producer más nuevo, y los demás van a ser como él. El offset queda en ese mensaje, como dice la [decisión 17](0017-the-function-says-how-far-it-saved.es-419.md).

**Todo lo demás se rechaza, con su motivo, y el consumer sigue:**

- Un mensaje sin ningún byte, o de la versión 1 que el decodificador rechaza.
- Un record sin valor, cuyo `payload` se guarda sin ningún byte.
- Una clave que falta o que no es el `event_id`.
- Un record sin hora.
- Un evento sin magnitud o sin profundidad, o con un número fuera de los límites del [plan](../plan.es-419.md).
- Un `event_id` vacío o con más de 255 bytes.
- Un texto con el carácter cero, también entre los otros ID.
- Una hora anterior al año 1 o posterior al año 9999: la del evento, la de su versión o la del record.

El motivo es uno de una lista fija de textos. Nunca tiene una parte del mensaje.

## Consecuencias

- Esto restringe la decisión 17, que hablaba de cualquier mensaje que no se puede leer.
- La versión es solo el primer byte. Entonces un mensaje de bytes aleatorios, de otro programa, también puede parecer una versión desconocida y detener al consumer, hasta que alguien mire. En este tópico no escribe nadie más que nuestro producer.
- Nada desaparece: los bytes quedan en `rejected_events`, y cada rechazo es una línea del log.
- Un producer que escribe mal todos los mensajes llenaría `rejected_events`, y el consumer no se detendría. El log y la tabla lo muestran.
- Un terremoto cuyo record no tiene hora no queda en `earthquakes`. Nuestro producer siempre envía una, así que sería un defecto para investigar.
- Los ID del USGS vistos hasta ahora tienen unos 10 caracteres. El límite de 255 es nuestro, y está muy por debajo de lo que acepta el índice.
- Por demostrar: solo un evento dentro de todos esos límites se convierte en un comando que escribe en `earthquakes`.
- La [decisión 46](0046-the-first-defect-gives-the-reason.es-419.md) tiene la lista de los motivos, y dice cuál vale cuando hay dos.
