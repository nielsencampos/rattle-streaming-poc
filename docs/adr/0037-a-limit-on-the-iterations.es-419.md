# 37. Un límite para las iteraciones, y la clave hecha una vez

[English](0037-a-limit-on-the-iterations.md) · [Português (Brasil)](0037-a-limit-on-the-iterations.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 25/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

SCRAM repite un cálculo sobre la contraseña, para que adivinarla cueste más. El servidor dice cuántas veces: 4.096 de forma predeterminada, y de 1 a 2.147.483.647. Nada en el cálculo mira el reloj ni escucha SIGTERM, así que un servidor falso podría retener al cliente unos 40 minutos en esta máquina.

Un número pequeño también es un riesgo. Un servidor falso recibe la prueba que envía el cliente, y después puede ensayar contraseñas contra ella en su propia computadora. Con 1 iteración, cada intento no cuesta casi nada.

Un prototipo en Rattle, con los mismos resultados que Python, en esta máquina. La mediana de 9 ejecuciones, o de 3 a partir de 100.000, del programa entero:

| Iteraciones | La clave hecha una vez | La clave rehecha cada vez |
|---|---|---|
| 4.096 | 4,6 ms | 9,7 ms |
| 100.000 | 107 ms | 216 ms |
| 1.000.000 | 1.079 ms | No se midió |

## Opciones

Para el número:

- **Sin límite.**
- **Solo un máximo.**
- **Un mínimo y un máximo.**
- **Mirar el reloj durante el cálculo.** Mantiene el tiempo límite de `open`, pero el cálculo deja de ser código puro.

Para la clave:

- **Rehacerla cada vez.** El código queda más cerca del texto del estándar, y tarda el doble.
- **Hacerla una vez, y guardar el resultado mientras dura el cálculo.**

## Decisión

**De 4.096 a 100.000.** Cualquier otro número es un error que lo dice, y no se envía ninguna prueba. El 4.096 es el número más pequeño que recomienda la RFC 7677.

**La clave se hace una vez.** Sus dos resultados quedan solo en la memoria, durante el cálculo, y nunca van a un archivo. La demostración tiene que mostrar que esto da lo mismo que el texto del estándar.

## Consecuencias

- Un servidor configurado por debajo de 4.096 o por encima de 100.000 es rechazado, aunque sea honesto. Su administrador cambia `scram_iterations` y define la contraseña de nuevo.
- La función `open` puede terminar después de su tiempo límite, por el tiempo del cálculo: aquí, unos 0,1 s como máximo, y más en una computadora más lenta.
- La memoria no se limpia después, y no se afirma nada sobre ella.
