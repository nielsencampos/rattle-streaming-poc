# 72. Cuándo sale el servidor MCP en Rattle

[English](0072-when-the-mcp-server-in-rattle-leaves.md) · [Português (Brasil)](0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El asistente inicia el servidor, y lo termina cerrando su entrada, o con una señal. El servidor en Rattle tiene un solo hilo, y responde una línea a la vez. Mientras espera a PostgreSQL, o a alguien que lea su salida, no lee la entrada, así que no vería el fin. El cliente de PostgreSQL termina una espera cuando un descriptor está listo, y solo uno ([decisión 35](0035-a-signal-does-not-stop-a-save.es-419.md)).

## Opciones

- **Ver el fin solo después de la pregunta.** Es simple, pero un asistente cerrado podría dejar un servidor atrás por hasta 30 segundos, con una de las 5 conexiones de `tremor_mcp`.
- **Un segundo hilo,** que lee la entrada. La prueba tendría que ser sobre dos hilos.
- **Un descriptor `epoll`,** que Linux deja listo cuando vino una señal, o cuando ya nadie puede escribir en la entrada.

## Decisión

**La tercera.** El cliente recibe el descriptor `epoll` en el lugar del descriptor de las señales, y no cambia. Si pasaron las dos cosas, gana la señal, y el log lo dice.

**Lo que llegó antes del fin se responde en orden, hasta la primera pregunta a PostgreSQL.** Ahí el servidor sale, sin preguntar: nadie espera la respuesta. Una última línea sin salto de línea también es una línea.

**Un archivo es diferente.** `epoll` no puede vigilarlo, y no tiene quien escriba en él para perder. Así que se responden todas sus líneas, también las preguntas.

**Cuando nadie lee la salida,** una escritura espera lugar, con un máximo de 4.096 bytes a la vez:

| Qué pasa | Qué hace el servidor |
|---|---|
| Viene una señal | Sale en el momento |
| La entrada sigue abierta | Espera, sin límite. El asistente está ahí, y solo está lento |
| La entrada terminó | Espera hasta 5 veces, 1 segundo cada una. Cada pedazo que sale empieza la cuenta otra vez. Después de eso, sale con el código 0 |
| Quien leía se fue | Sale en el momento, con el código 0 y `stopped: the input ended` |

Así que, después del fin de la entrada, nunca se queda trabado para siempre: cada pedazo espera como máximo 5 segundos, y las respuestas que faltan son un número fijo de pedazos. Eso vale para pipes y sockets, que son los que usan los asistentes. Una terminal que nadie lee puede decir que tiene lugar y después retener la escritura, sin fin, y el servidor no ve ni un `SIGTERM`.

**Sin ninguna línea en el log, sale con el código 1** si el descriptor 0, 1 o 2 está cerrado cuando se inicia. El próximo que abriera recibiría ese número, y una respuesta podría ir a PostgreSQL. Es igual si Linux rechaza las señales o `epoll`, o si el contrato dentro del programa está mal.

## Consecuencias

- Un `ping` espera a la pregunta que vino antes: hasta 30 segundos, si la conexión se abre despacio y se cae, dos veces.
- `Ctrl+D` en una terminal solo se ve después de la pregunta. Cerrar la terminal se ve en el momento.
- Probado, para todas las llamadas de sistema del proceso: cada pregunta a PostgreSQL viene de una línea de la entrada que es una llamada buena de una herramienta, con argumentos buenos. Va como máximo dos veces, y la segunda solo si la conexión se cayó. Cada respuesta sale entera antes de tratar la línea siguiente, menos la última. Después de un error del cliente no queda conexión, y la que existe al final se cierra una vez.
- Solo verificado, por `scripts/check_mcp.py`: los tiempos, los códigos de salida, qué línea del log sale, y que el servidor sale. Un programa que nunca termina pasaría la prueba formal.
- La conexión prepara las ocho preguntas cuando se abre, como hace el cliente. Así que una tabla que falta da el error en todas las preguntas.
