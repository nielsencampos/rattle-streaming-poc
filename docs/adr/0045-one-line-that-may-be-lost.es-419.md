# 45. Un evento, una línea, y una línea puede perderse

[English](0045-one-line-that-may-be-lost.md) · [Português (Brasil)](0045-one-line-that-may-be-lost.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El [plan](../plan.es-419.md#decisiones) dice que solo los programas escriben líneas de log, en la salida de errores, que un texto de afuera nunca puede empezar otra línea, y que un log que falla no detiene al consumer ni pierde un evento. No dice cómo se escribe una línea, byte por byte. Los tres consumers escriben las mismas líneas, y los de Python y Go se escriben solo a partir de los textos.

Antes de la decisión, un programa en Rattle corrió en Linux 7.0 con cada tipo de salida de errores, una o dos veces cada uno:

| Salida de errores | Qué ocurrió |
|---|---|
| Un pipe lleno, sin nadie que lea | El programa se detuvo en el `write`, y SIGTERM no lo sacó de ahí en 5 segundos |
| Un pipe con la otra punta cerrada | Error `EPIPE`, y el programa siguió |
| Un pipe con espacio, después de preguntar con `poll` | 4.096 bytes salieron enseguida, y 4.097 esperaron |
| Cerrada antes de que el programa empezara | Lo siguiente que abrió el programa recibió el número 2 |
| Un disco sin espacio | Error `ENOSPC` |

## Opciones

- **Escribir y esperar.** Quien deja de leer el log detiene al consumer.
- **Hacer que la salida de errores no espere nunca.** Eso también cambia la salida de quien la comparte con el programa.
- **Guardar las líneas en la memoria e intentar después.** Más código, un límite para elegir y líneas fuera de orden.
- **Preguntar si hay espacio, y perder la línea si no lo hay.**

Y para un texto que no es ASCII visible: escribir el UTF-8 como es, lo que necesita un decodificador y deja entrar caracteres invisibles; o escribir cada uno de esos bytes como un código.

## Decisión

### El formato

Una línea tiene cinco partes, en este orden: la hora, un espacio, el nivel, un espacio y el texto. Un salto de línea, el byte 10, termina la línea.

```text
2026-12-25T18:59:03.123Z INFO batch saved: 37 records, next offset 120
```

- **La hora** tiene siempre 24 bytes: `YYYY-MM-DDTHH:MM:SS.mmmZ`, en UTC, con los milisegundos redondeados hacia abajo. Una hora anterior a 1970 se escribe como `1970-01-01T00:00:00.000Z`, y también una que el reloj no informó. Una hora posterior a 9999 se escribe como `9999-12-31T23:59:59.999Z`.
- **El nivel** es `INFO`, para lo que es normal; `WARNING`, para lo que pasa solo o quedó afuera, como una conexión perdida o un evento rechazado; o `ERROR`, para lo que detiene el programa. No hay otro, ni espacios para alinear.
- **El texto** se ve como bytes, en UTF-8 si tiene letras fuera de ASCII. Solo sus primeros **512 bytes** van en la línea, contados antes de cualquier reemplazo. El corte puede dividir una letra. Si había más, tres puntos, `...`, vienen justo después de ellos.
- **Cada byte del texto** de 32 a 126 va como es, menos la barra invertida, 92. Cualquier otro byte, y también la barra invertida, se convierte en cuatro caracteres: `\x` y sus dos dígitos en hexadecimal, con letras minúsculas. Así, un salto de línea es `\x0a`, una barra invertida es `\x5c` y `é` es `\xc3\xa9`.
- **Sin texto,** la línea igual tiene el espacio después del nivel.

Entonces la línea más larga tiene 2.085 bytes. `testdata/log-lines.json` tiene ejemplos, cada uno con la hora, el nivel, los bytes del texto y la línea. Las pruebas en Rattle y en Python usan ese archivo, y el consumer en Go también lo va a usar.

### La salida

`rattle/log` lee el reloj, le pregunta a Linux con `poll`, sin esperar, si la salida de errores tiene espacio, y solo entonces hace un `write` de la línea completa. Sin espacio, o con cualquier error, la línea se pierde y nada se intenta de nuevo. `write` devuelve `true` solo si Linux aceptó la línea completa.

### Lo que el consumer tiene que hacer

- **Contar las líneas que se perdieron,** que son aquellas en que `write` devolvió `false`, y decir cuántas fueron en la próxima línea que salga. El informe de la Fase 7 compara el log con la base de datos, así que una pérdida tiene que verse.
- **Comprobar que el descriptor 2 está abierto antes de abrir cualquier cosa.** Si está cerrado, el próximo archivo o conexión recibe el número 2, y el log se escribiría en él.
- **Nunca poner una contraseña o un mensaje de SCRAM en un texto.** La biblioteca no sabe qué son.

Los consumers en Python y Go tienen las mismas tres obligaciones, y el mismo formato. Cómo escriben es elección de cada uno, siempre que un log que falla no detenga al consumer ni pierda un evento.

## Consecuencias

- **El log no es el registro de lo que se rechazó.** La [decisión 39](0039-what-is-refused-and-what-stops.es-419.md) dice que cada rechazo es una línea del log. Esa línea puede perderse. El registro completo es la tabla `rejected_events`, que se guarda en la misma transacción que el offset.
- **La última línea también puede perderse.** La [decisión 44](0044-when-docker-starts-it-again.es-419.md) le deja el motivo por el que se detuvo el consumer, y con ella se va la cuenta de las líneas perdidas antes. Un contenedor que no está corriendo todavía muestra que se detuvo, pero no por qué.
- Un texto de afuera todavía puede imitar uno de nuestros mensajes, pero solo dentro de su propia línea, después de la hora y del nivel.
- Quien lee el log ve `\xc3\xa9`, y no `é`. A cambio, ningún byte de un mensaje puede mover el cursor ni cambiar los colores de una terminal.
- Un texto que termina en tres puntos parece uno que fue cortado. Solo se corta un texto con más de 512 bytes.
- Si un disco se llena en medio de una línea, una parte de ella queda ahí sin salto de línea, y la próxima línea continúa a partir de ella. El programa la cuenta como perdida.
- No se garantiza que un `write` en una terminal o en un disco lento no espere. En un pipe, vale si solo este programa escribe en él.
- `logging`, de Python, y `log/slog`, de Go, no escriben este formato por sí solos: `slog` dice `WARN`, por ejemplo. Cada uno necesita su propio formateador.
- El formato del producer sigue siendo otro, y queda como está hasta un pull request solo para eso.
- [La página del consumer](../consumer.es-419.md) tiene las frases que escriben los tres consumers. También dice cómo sale el número de líneas perdidas: en una línea propia.
