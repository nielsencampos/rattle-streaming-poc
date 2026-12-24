# Diario de la Fase 3: el cliente de Kafka

[English](phase-3.md) · [Português (Brasil)](phase-3.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. Un asistente de IA hace el trabajo, en la mini PC del mantenedor, así que los tiempos son de esa máquina. Los experimentos de esta página fueron programas descartables, fuera del proyecto: lo que importa de ellos está aquí.

## Antes del primer pull request: el reconocimiento

24/12/2026. Cuatro preguntas, antes de cualquier código del cliente. Nada cambió en el proyecto.

**1. ¿Una sola espera puede ver el socket y el SIGTERM juntos?** Sí. Un programa se suscribe con `std::signal::Signals`, conecta sin bloquear (`EINPROGRESS`, después `poll`, después `SO_ERROR`) y espera hasta 5 segundos por los dos en un solo `poll`. Un servidor en Python hizo el otro lado:

| Qué pasó durante la espera | Qué vio el programa | Tiempo hasta salir |
|---|---|---|
| SIGTERM, 20 veces | la señal, todas las veces | 0,81 ms como máximo |
| Bytes | bytes | 0,32 ms |
| El servidor cerró | el fin de la conexión | 0,46 ms |
| Los dos juntos | la señal, que mira primero | 0,53 ms |
| Nada | nada | los 5 segundos |

Está probado formalmente que el programa nunca entra en pánico. Los tiempos solo se midieron. El tactic por omisión dejó dos objetivos, que cada entrada de `poll` empieza sin respuesta, cerrados con `next_entry` y `no_entries`. La lectura del código de `Signals` mostró una regla: falla si el programa ya intentó crear un hilo.

**2. ¿Cómo recibe una biblioteca una función con contrato, y qué se puede probar de un loop que nunca termina?** Con un trait que tiene un miembro fantasma, un valor que solo existe en la prueba formal. El loop tiene un invariante, y en cada llamada la biblioteca tiene que probar lo que el método exige. El primer prototipo tenía un método que guarda, una fuente de `records` de la que no se sabe nada y un loop sin fin. Se probó con un lema corto. Cinco errores puestos a propósito, todos rechazados.

**3. ¿Qué errores pasan solos?** El código de Kafka 4.4.0 tiene la respuesta en dos lugares, que no coinciden: la clase de cada error, en `Errors.java`, y lo que hace el consumidor, en `FetchCollector.handleInitializeErrors`. Según la clase, el error 2, un mensaje corrupto, se puede pedir de nuevo, y el consumidor se detiene en él. La [decisión 21](../adr/0021-how-long-to-wait-and-when-to-stop.es-419.md) tiene la lista.

**4. ¿Y si la dirección anunciada no es 127.0.0.1?** Ya no lo es: nuestro Compose anuncia `localhost`. [Decisión 22](../adr/0022-where-the-client-connects-and-starts.es-419.md).

### Lo que hizo un Kafka real

El Kafka 4.4.0 de nuestro Compose, en un proyecto propio, borrado después. Los límites de Fetch, con 15 `records` de 100 kB y 3 segundos de espera máxima:

| Pedido | Tiempo | Qué vino |
|---|---|---|
| `min_bytes` 1 MiB, `partition_max_bytes` 1 MiB | 14 ms | 1.048.576 bytes de `records` |
| `min_bytes` 1 MiB y 1 byte, `partition_max_bytes` 1 MiB | 3.007 ms | lo mismo |
| `min_bytes` 1 MiB, `partition_max_bytes` 2 MiB | 4 ms | 1.501.080 bytes |
| `min_bytes` 2 MiB, `max_bytes` 1 MiB, `partition_max_bytes` 4 MiB | 2 ms | 1.048.576 bytes |
| 200 kB, con 100 kB que llegan a los 0,5 s y 150 kB a 1 s | 1.006 ms | los dos |
| Un batch de 2,5 MB, con límites de 1.000 bytes | 4 ms | el batch entero |
| Un offset muy por encima del final | 4 ms | error 1 |

La segunda línea es la trampa que el mantenedor sospechaba: los datos estaban ahí, y Kafka esperó todo el tiempo. La cuarta muestra que Kafka baja el `min_bytes` hasta el `max_bytes`, pero no hasta el límite de la partición.

Después Kafka dejó de estar mientras cinco loops le preguntaban, cada uno cada 20 ms: Metadata, el primer y el último offset, y Fetch desde un offset descartado y desde el final.

| | `docker restart` | `docker kill`, después `docker start` |
|---|---|---|
| Antes de cerrar | error 6 en Fetch y ListOffsets, 5 en Metadata | nada |
| Hasta responder de nuevo | 3,2 s | 12,5 s |
| Mientras tanto | conexiones rechazadas, y muchas aceptadas y cortadas | conexiones rechazadas; el filtro de la salida escondió las cortadas |
| Un offset bueno respondido con error 1 | nunca | nunca |

**Una corrida que no dijo nada.** La primera corrida con `docker kill` observó durante 12 segundos después del inicio, y Kafka todavía no había vuelto. Corrió de nuevo con 28 segundos.

Cada caso corrió una vez, así que "nunca" es lo que se vio, no una regla. El puerto acepta y corta conexiones por Docker, que lo abre antes que Kafka. Así que una conexión no es señal de que Kafka volvió, y la espera solo vuelve al comienzo después de una respuesta buena.

## Pull request 1: las decisiones

24/12/2026. El mantenedor aprobó el reconocimiento y las seis decisiones, con cinco cambios, y pidió la respuesta solo con batches de control en el prototipo.

**El prototipo encontró un hueco en su propia especificación.** El primer contrato decía que lo guardado es exactamente donde empiezan los próximos `records`. Una respuesta solo con batches de control rompe eso, porque el offset avanza y no se guarda nada. Así que "igual" pasó a ser "no después". Se probó en la primera corrida, y 5 de 6 errores puestos a propósito se rechazaron. El sexto pasó: después de un `TryAgain`, el loop saltaba al próximo offset, y los `records` que faltaban desaparecían en silencio. "No después" acepta cualquier salto, no solo por encima de batches de control.

La corrección tiene dos partes:

- La fuente de los `records` dice qué `offsets` tienen un record para la aplicación, y promete que cada respuesta los trae todos. Esa es la suposición sobre Kafka, ahora escrita.
- El invariante del loop dice que no hay ninguno de esos `records` entre lo guardado y el offset actual. La función que elige los `records` tiene que dar exactamente los del rango, y no solo algunos.

Este es el invariante del loop, con la definición que usa:

```antt
turns = λ now. (g.H-Handler.position now.handler.old ≡ now.saved) × (now.saved ≤ now.offset)
  × Covers g.S-Source.is_record now.saved now.offset [];

Covers is_record low high xs = (x : ℕ) → low ≤ x → x < high → is_record x ≡ true → Has x xs
```

Con dos lemas sobre la elección de los `records`, todo se probó. `bazel build` llevó 4 min 10 s para el prototipo antes de esta corrección, casi todo en la biblioteca de Rattle, con el caché vacío, y 3,5 s para el corregido.

**Roto a propósito**, uno por vez, los 9 rechazados por la verificación rápida, `.dev`: el salto después de un `TryAgain`; `saved_to` antes del comienzo; `saved_to` después del próximo offset; el SIGTERM en la espera que da el próximo offset como guardado; un batch de control contado como guardado; una respuesta con un record tratada como control; `records` viejos entregados; el primer record perdido; y una función que dice que guardó menos que su posición.

**Al correr:** la función pidió otro intento en el offset 3, pasó por un batch de control en 5 y 6, y se detuvo en el 8. Imprimió 0, 1, 2, 3, 4 y 7, una vez cada uno. Con la señal en la espera, salió en el 3 sin un nuevo intento. La fuente y la señal se inventaron dentro del programa: aquí no hubo red ni SIGTERM de verdad.

**Qué cambia en los próximos pull requests.** Un contrato que solo dice "dentro del rango" también acepta perder `records`. Las reglas del pull request 2 tienen que decir qué `records` salen, y no solo dónde pueden estar.

**La revisión.** `/ponytail-review` encontró dos errores en las decisiones, los dos corregidos. La regla sobre el líder en la decisión 22 detendría al cliente en cada reinicio de Kafka, porque en ese momento Metadata da el error 5 y el líder -1: ahora los códigos de error van primero. Y la decisión 17 no decía qué pasa cuando el SIGTERM llega durante la función y la respuesta es `TryAgain`: el cliente sale.

**Una regla que estaba equivocada.** El mantenedor aprobó el pull request y pidió una regla más en la decisión 21: una respuesta que llega entera, pero equivocada, detiene al cliente. Uno de los casos era una partición que se pidió y falta. Antes de escribirla, cada caso se buscó en el código de Kafka 4.4.0, en busca de un motivo para intentar de nuevo. Para los otros no se encontró ninguno. Pero el consumidor no falla cuando falta una partición: `FetchSessionHandler` tiene un camino para una respuesta sin ningún tópico, con el comentario de que eso no es un error. En el broker, `KafkaApis` manda exactamente eso, a propósito, a un cliente que se pasó de una cuota.

Así que la primera regla detendría a un cliente sano el día en que alguien configurara una cuota. Nuestro Compose no tiene ninguna, así que ningún test con él lo mostraría. La regla ahora tiene esa única excepción. Todo esto sale de leer el código: el pull request 6 lo prueba con una cuota de verdad, y tiene que mostrar la espera, que ningún `record` se pierde ni se repite, y que el cliente avanza aunque la cuota siempre se exceda.
