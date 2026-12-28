# 68. Rattle lee JSON sin límite de profundidad

[English](0068-json-has-no-limit-of-depth.md) · [Português (Brasil)](0068-json-has-no-limit-of-depth.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El servidor MCP en Rattle recibe del asistente una línea de JSON para cada pedido, y Rattle no tiene una biblioteca para eso. Entonces `rattle/json` lee JSON por su cuenta, y lo que acepta tiene que estar escrito antes de probarlo.

La [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) dice cómo se escribe JSON, y deja algunas opciones abiertas: cuántas listas pueden estar una dentro de otra, qué significa un nombre que viene dos veces, y qué hacer con `"\ud800"`, que es la mitad de un carácter.

Un lector que se llama a sí mismo para cada lista dentro de otra usa más pila con cada una, y una línea larga de `[` puede terminar el programa. Las pruebas no ven la pila.

## Opciones

- **Un límite de profundidad.** Mantiene pequeña la pila. Pero es una regla más, con un número que nadie pidió, y una línea buena sería rechazada. Las bibliotecas de los otros dos servidores no coinciden en uno: la de Python rechazó 200 listas, una dentro de otra, y la de Go aceptó 250.
- **Sin límite, y un lector que se llama a sí mismo.** Es corto, pero el tamaño de la línea decide cuánta pila usa.
- **Sin límite, y un bucle.** Lo que no terminó queda en una lista en la memoria, y no en la pila. Cuesta más trabajo probarlo.

## Decisión

**No hay límite de profundidad, y el lector es un bucle.** Un valor también se guarda como una sola lista, sin nada dentro de nada. Entonces mirar dentro de él y liberarlo también son bucles.

**El tamaño de la línea le toca a quien llama.** La memoria crece con la línea y con nada más, así que quien limita la línea limita la memoria. La biblioteca no conoce los 64 KiB de los servidores MCP.

**La mitad de un par se rechaza.** La gramática de la RFC la permite, y dice que no se puede prever lo que los programas hacen con ella. No es un carácter, y no tiene UTF-8. La biblioteca del servidor en Python también la rechaza, y la de Go la acepta. Las dos mitades juntas son un carácter.

**Un nombre que viene dos veces queda dos veces, y el último es el que se encuentra.** Las bibliotecas estándar de Python y Go también encuentran el último.

**Hay una sola respuesta para una línea mala:** no es JSON. La respuesta no dice dónde ni por qué, porque nadie lee eso. Lo que no es UTF-8 también es una línea mala.

**Un número guarda los bytes que se escribieron.** Entonces `20`, `20.0` y `2e1` siguen siendo diferentes, y ningún número es demasiado grande.

## Consecuencias

- Probado: una línea solo se acepta si toda ella es un valor JSON en UTF-8, con esa única diferencia de la RFC, y una línea así nunca se rechaza. El valor es el que está escrito. La lectura nunca entra en pánico, y siempre termina.
- Solo comprobado con tests: un millón de listas, una dentro de otra, se leen y se liberan sin agotar la pila.
- Solo medido: el tiempo se duplica cuando la línea se duplica. En el peor caso encontrado, una línea de solo `[`, la memoria es de 48 bytes por cada byte de la línea: unos 3 MB para 64 KiB.
- Los textos y los nombres de un valor están en UTF-8, y sus números son números de JSON. Los tipos lo garantizan, y está probado que esa garantía nunca rechaza una línea buena. La primera versión dejó el UTF-8 sin probar. Quien escribe JSON necesita las dos cosas.
- Quien llama y no limita la línea no limita la memoria.
