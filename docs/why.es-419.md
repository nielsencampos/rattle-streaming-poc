# Por qué este proyecto

[English](why.md) · [Português (Brasil)](why.pt-BR.md) · **Español (Latinoamérica)**

Esta página es una opinión: la apuesta detrás del proyecto, y no un resultado de él.

## La apuesta

Los lenguajes de hoy se hicieron para que las personas escriban y lean. Cuando una IA escribe la mayor parte del código, la pregunta cambia. Ya no es si el código es fácil de escribir, sino cómo confiar en lo que se escribió. Un agente escribe mil líneas más rápido de lo que una persona revisa diez.

Un lenguaje con contratos y pruebas formales tiene una respuesta. El contrato dice qué debe ocurrir, la IA escribe el código y la prueba, y el compilador rechaza una prueba que no se sostiene. La persona revisa la intención, y no cada línea.

Esto también es bueno para quien escribe código. Un contrato es una especificación que no envejece en silencio, ya que el código debe coincidir con ella en cada compilación.

El mantenedor lo dice así:

> Confío, siempre que haya código y documentación, y que yo pueda verificarlo.

## Por qué Rattle

Rattle pone el código, el contrato y la prueba en el mismo lenguaje y lleva la prueba hasta el ejecutable. Es una versión preliminar de investigación, sin mantenimiento, y puede que nunca sea un producto. La apuesta es por la idea, y no por este lenguaje. Si la idea llega a Rust, a Python o a un lenguaje que todavía no existe, saber escribir un contrato seguirá siendo útil.

## Los símbolos

Las pruebas tienen símbolos que ningún teclado tiene, como `ℕ`, `≡` y `⊥`. Para la mayoría de los lenguajes de programación, ese cambio no valía la pena: un símbolo se lee muchas veces, pero antes alguien tiene que escribirlo, así que el código se quedó con lo que tiene el teclado. Cuando es la IA la que escribe, ese costo casi desaparece, y lo que queda es la facilidad de leer.

Dos líneas de nuestra [primera prueba](../rattle/here/specs/Lib.antt), sobre el código de salida 0:

```text
Exits zero [ _, _, _, reply ] = bytes_read reply ≡ greeting
Exits zero _ = ⊥
```

Dicen: para salir con 0, se hicieron cuatro llamadas, y los bytes que leyó la última son iguales (`≡`) al saludo. Salir con 0 de cualquier otra forma es imposible (`⊥`). Los símbolos todavía hay que aprenderlos, pero son pocos, y son los mismos que usa la matemática.

## Qué puede mostrar que la apuesta está equivocada

- **El contrato puede estar equivocado.** Una prueba dice que el código hace lo que dice el contrato, y no que el contrato sea lo que queríamos. Alguien todavía tiene que leerlo.
- **El mundo queda afuera.** Ninguna prueba cubre la red, el disco, Kafka o PostgreSQL. Cubre lo que nuestro código hace con lo que ellos responden.
- **El costo puede ser demasiado alto.** Construir el compilador lleva horas, y una prueba puede ser mucho más larga que el código. Este proyecto mide las dos cosas.

Esto es un laboratorio. No hay acierto ni error, hay experimento y observación. Por eso, el proyecto no intenta mostrar que la apuesta es correcta. Construye algo real, con un flujo de datos reales, y registra lo que las pruebas dieron y cuánto costaron. El [diario](journal/phase-0.es-419.md) cuenta la historia de cada fase, y el [plan](plan-1.0.es-419.md) dice lo que las pruebas dirán y lo que no.

## El lema

> En TI nada es imposible, solo lleva más tiempo y más *gambiarras*.

*Gambiarra* es la palabra brasileña para un arreglo ingenioso con lo que hay a mano. Quien mantiene el proyecto tiene una definición formal: "un artificio técnico de desvío". Aquí, cada una que importa se convierte en una [decisión](adr/README.es-419.md), con su motivo y su precio. Desde entonces es una decisión de arquitectura documentada, con restricciones conocidas.
