# 69. El JSON se escribe a partir de valores siempre buenos

[English](0069-json-is-written-from-values.md) · [Português (Brasil)](0069-json-is-written-from-values.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

El servidor MCP en Rattle responde a cada pedido con una línea de JSON. Entonces `rattle/json` también tiene que escribir, y lo que escribe tiene que ser JSON que `read` acepta, sin un salto de línea en el medio: el salto de línea es donde termina la respuesta.

Tres cosas pueden salir mal: un texto que no está en UTF-8, bytes que no son un número, y una lista o un objeto mal formado. Alguien tiene que garantizar que ninguna de ellas llegue a la escritura.

## Opciones

- **`write` puede fallar.** Entonces quien llama necesita una respuesta para un error que nunca debería ocurrir.
- **`write` pide valores buenos.** Entonces quien llama tiene que probarlo, y un programa sin prueba puede romper la regla.
- **No se puede crear un valor malo.** El trabajo se hace una sola vez, en la biblioteca.

## Decisión

**Un valor siempre es bueno, y `write` no puede fallar.** Un texto se crea de un `&str`, que está en UTF-8. Un número se crea de un `i64`, o es uno que se leyó. Una lista se crea de valores, y un objeto, de nombres y valores. Ninguna función recibe los bytes de un número, y ninguna le pide nada a quien llama.

**`copy` toma una parte de un valor que se leyó.** El servidor la necesita para responder con el mismo `id` del pedido, y un número mantiene los bytes que tenía.

**Hay una sola manera de escribir cada valor:** sin espacios, y con escape solo para las comillas, la barra invertida y los 32 caracteres de control. Los caracteres fuera de ASCII salen como son, `U+2028` también.

**El salto de línea del final no se escribe.** Quien envía la línea lo agrega.

**Un nombre que viene dos veces en un objeto queda dos veces.** La biblioteca no lo impide. Buscarlo costaría tiempo en cada objeto, y los nombres del servidor son fijos.

## Consecuencias

- Probado: lo que da `write` es JSON del mismo valor, según la misma gramática que sigue `read`, que no cambió. Entonces `read` devuelve el mismo valor. No hay ningún byte por debajo de 32. Los dígitos de un número creado de un entero son los de ese entero. La escritura nunca entra en pánico, y siempre termina.
- Solo comprobado con tests: un millón de listas, una dentro de otra, se copian y se escriben sin agotar la pila. Los bytes son los que escribe Python, para las herramientas de los servidores MCP y para líneas al azar.
- Solo medido: poner un valor en una lista o en un objeto mueve sus textos, y no copia los bytes. Los nodos del valor sí se mueven en cada nivel.
- Un número con parte decimal solo puede venir de una línea que se leyó. Las respuestas de los servidores tienen los decimales como textos ([decisión 65](0065-each-server-checks-the-values.es-419.md)), así que hoy no hace falta nada más.
