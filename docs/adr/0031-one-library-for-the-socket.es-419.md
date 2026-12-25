# 31. Una sola biblioteca para el socket de los dos clientes

[English](0031-one-library-for-the-socket.md) · [Português (Brasil)](0031-one-library-for-the-socket.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El cliente de Kafka tiene una capa fina que conecta, envía, recibe, espera con un límite de tiempo y oye el SIGTERM. Tiene prueba formal, y tests con un servidor falso y un Kafka real. El cliente de PostgreSQL necesita lo mismo.

## Opciones

- **Copiarla.** El cliente de Kafka no cambia. Pero unas 600 líneas y sus pruebas formales pasan a existir dos veces, y un arreglo en una puede no llegar nunca a la otra.
- **Compartirla.** El código va a una biblioteca propia, y el cliente de Kafka se prueba y se testea de nuevo.

## Decisión

Compartirla, en un pull request propio, antes de cualquier código del cliente de PostgreSQL. Lo que se muda es lo que no dice nada sobre Kafka: las esperas, los bytes, y cómo una conexión se abre y se cierra. El tamaño delante del mensaje y los números de los pedidos se quedan en el cliente de Kafka.

Ninguna regla cambia, y ningún contrato queda más débil. Las reglas son las de las decisiones [24](0024-how-the-bytes-of-a-message-move.es-419.md) y [25](0025-how-a-connection-opens-and-closes.es-419.md).

## Consecuencias

- Todas las verificaciones de la Fase 3 corren de nuevo, también las que usan un Kafka real.
- Un cambio en esta biblioteca ahora se tiene que probar en los dos clientes.
- Un contrato puede necesitar otra forma para servir a los dos. Si una regla tuviera que cambiar, el trabajo se detiene y el responsable del proyecto decide.
