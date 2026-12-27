# 1. Llamadas al sistema directas y códecs puros

[English](0001-raw-system-calls-and-pure-codecs.md) · [Português (Brasil)](0001-raw-system-calls-and-pure-codecs.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Los clientes necesitan TCP. En Rattle, una llamada a C es un axioma, y un axioma falso anula todas las garantías. La biblioteca estándar tiene `TcpStream`, pero ningún contrato dice qué bytes transporta.

## Opciones

- **Sockets en C.** Todos los conocen, y nada sobre ellos está probado.
- **`std::net::TcpStream`.** Cómodo, pero sus funciones deben ser `#[unconfined]`, y cualquier afirmación sobre los bytes termina ahí.
- **`std::os::linux`.** Una función por llamada al sistema. Cada contrato dice qué bytes se enviaron y se recibieron.

## Decisión

Usamos `std::os::linux`, en una capa fina que solo abre, lee, escribe y cierra. Todo lo demás, los códecs y el estado de cada sesión, es código puro: entran bytes, salen bytes. El código puro puede ser `#[total]`, es decir, nunca entra en pánico y siempre termina.

## Consecuencias

- Las pruebas difíciles nunca tocan la red, y los códecs se pueden probar sin servidor.
- Las lecturas parciales, las escrituras parciales y las llamadas interrumpidas quedan a nuestro cargo.
- El código que hace E/S no puede ser total. Nada prueba que la red responda.
- La [decisión 26](0026-the-loop-tries-again-tells-and-ends.es-419.md) cambió una parte de esto: los bucles por encima de la capa fina también son `#[unconfined]`, y sus pruebas no dicen nada de las llamadas.
- El ejemplo mínimo, [`rattle/here`](../../rattle/here/src/main.rt), se probó el 23/12/2026.
