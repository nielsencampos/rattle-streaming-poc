# 24. Cómo salen y llegan los bytes de un mensaje

[English](0024-how-the-bytes-of-a-message-move.md) · [Português (Brasil)](0024-how-the-bytes-of-a-message-move.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 24/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Una llamada a Linux puede llevar o traer solo una parte del mensaje. En el camino, el servidor puede quedarse en silencio, cerrar o mandar un byte a la vez, y puede llegar SIGTERM. La [decisión 21](0021-how-long-to-wait-and-when-to-stop.es-419.md) le da a cada pedido un solo límite de tiempo, y dice que una conexión perdida se intenta de nuevo. No dice qué errores de Linux son una conexión perdida.

## Opciones

- **La espera:** un límite de tiempo en el socket, que vuelve a empezar con cada byte y no ve una señal; o `poll` antes de llamadas que nunca esperan.
- **Un error de Linux:** conectar siempre de nuevo, lo que esconde para siempre un defecto nuestro; o solo para una lista de errores.
- **Cada lectura:** 4 KiB, 64 KiB o 1 MiB por vez.

## Decisión

**Cada vuelta** lee el reloj, espera con `poll` al socket y a una señal al mismo tiempo, y mueve bytes con una llamada que nunca espera. Un envío lleva todo lo que falta del mensaje. `MSG_NOSIGNAL` hace que una conexión cerrada sea un error, y no un SIGPIPE.

**El límite de tiempo** es un solo momento, calculado una vez para el pedido y toda la respuesta. El reloj es `CLOCK_MONOTONIC`, que no se mueve cuando alguien ajusta la hora de la computadora. `poll` cuenta en milisegundos, así que lo que falta se redondea hacia arriba: el último milisegundo es una espera de 1 ms, y no muchas de 0. Las dos lecturas del reloj dejan afuera la parte menor que un milisegundo, así que el límite puede terminar hasta 1 ms antes, o la espera menos de 1 ms después de él, más el tiempo que Linux tarda en despertar al programa. Una espera se corta en 2.147.483.647 ms, o 24 días, porque `poll` toma un número mayor como negativo, y espera para siempre.

**Lo que responde `poll`.** Ninguna respuesta lleva a esperar de nuevo sin que nada haya cambiado:

| Respuesta | Qué hace el cliente |
|---|---|
| Una señal | Sale, antes de cualquier otro byte. La señal no se consume: sigue ahí para el programa |
| El socket está listo | Mueve bytes |
| `POLLERR` o `POLLHUP`, que vienen sin que nadie los pida | Intenta mover los bytes, y el error de esa llamada dice el motivo. Si Linux entonces dice "no está listo", es una conexión perdida |
| `POLLNVAL`, un descriptor que no es válido, o una respuesta sin nada | Se detiene |
| Nada en ese tiempo | Lee el reloj otra vez |

**Qué quiere decir un error de Linux:**

| Errores | Qué hace el cliente |
|---|---|
| `EINTR` (4), y `EAGAIN` (11) después de un socket que estaba listo | Otra vuelta, con el mismo límite |
| `ENOMEM` (12), `EPIPE` (32), `ENETDOWN` (100), `ENETUNREACH` (101), `ENETRESET` (102), `ECONNABORTED` (103), `ECONNRESET` (104), `ENOBUFS` (105), `ETIMEDOUT` (110), `ECONNREFUSED` (111), `EHOSTDOWN` (112), `EHOSTUNREACH` (113) | Conecta de nuevo. `ENOMEM` y `ENOBUFS` son falta de memoria en Linux, que puede pasar |
| Cualquier otro, como `EBADF` (9) y `EINVAL` (22) | Se detiene, porque es un defecto nuestro |

**El tamaño** de una respuesta va de 4 hasta el límite de la [decisión 20](0020-a-limit-on-each-response.es-419.md). Cualquier otro detiene al cliente antes de pedir un byte más. El cliente del propio Kafka acepta de 0 a 3, pero toda respuesta tiene los 4 bytes del `correlation_id`.

**Cada lectura** pide lo que falta, hasta 65.536 bytes. Para 100 MiB en esta máquina, la mediana de 5 veces:

| Pedido por vez | Tiempo | Vueltas |
|---|---|---|
| 4 KiB | 79 ms | 25.870 |
| 16 KiB | 41 ms | 6.607 |
| 64 KiB | 15 ms | 1.685 |
| 256 KiB | 15 ms | 1.443 |
| 1 MiB | 14 ms | 1.383 |

Más de 64 KiB no trae ninguna ventaja, y el buffer queda en la pila.

## Consecuencias

- Después de cualquier error, la conexión puede tener una parte de un mensaje, y no se puede usar de nuevo. Por ahora, solo el texto de las funciones lo dice. El pull request 4 lo convierte en un tipo: la función recibe la conexión, solo la devuelve cuando sale bien, y la cierra cuando hay un error.
- `ask` no mira el `correlation_id`. Las reglas de Fetch ya lo hacen, y el pull request 4 lo hace para los otros pedidos.
- Un error que no está en la lista detiene a un cliente sano. Es a propósito: se ve, y la lista puede crecer.
- Los descriptores entran como números. Nada prueba que son los correctos, solo los tests.
- Que el reloj nunca vuelve atrás, y lo que Linux quiere decir con cada respuesta, son suposiciones.
- La [decisión 25](0025-how-a-connection-opens-and-closes.es-419.md) es ese tipo, y agrega dos errores a la lista de las conexiones perdidas: `ENFILE` (23) y `EADDRNOTAVAIL` (99).
