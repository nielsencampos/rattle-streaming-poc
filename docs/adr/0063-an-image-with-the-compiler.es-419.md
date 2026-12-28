# 63. Una imagen con el compilador, para repetir las pruebas formales

[English](0063-an-image-with-the-compiler.md) · [Português (Brasil)](0063-an-image-with-the-compiler.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 28/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Rattle no tiene un binario listo. Construir su compilador llevó 3 h 42 min en la mini PC, así que casi nadie repite nuestras pruebas formales. El [diario de la Fase 0](../journal/phase-0.es-419.md#lo-que-queda-abierto) dejó abierta la pregunta de publicar el compilador.

## Opciones

- **No publicar nada.** Quien quiere verificar las pruebas formales construye antes el compilador.
- **Un archivo en una release.** Es solo el compilador: todavía falta juntar el resto de Rattle, Bazel y las herramientas, en las versiones correctas.
- **Una imagen solo con el compilador.** El mismo problema, en otro paquete.
- **Una imagen con todo lo que necesitan las pruebas formales.** Un comando corre `scripts/check_rattle.sh`.

## Decisión

**Una imagen con todo lo que necesitan las pruebas formales.** Tiene el compilador listo, Rattle en el commit fijado, Bazel, las herramientas y las licencias de lo que va adentro. Nuestro código no está en ella: entra al momento de correrla.

El mantenedor la publica en el registro de GitHub, después del merge del pull request que la trae, con una etiqueta fija. Las imágenes de los tres consumers eran para la Fase 7, pero el mantenedor las publicó el mismo día. La Fase 7 publica otras, si algo cambia.

**Hay dos `antt`, y no son el mismo.** `antt` es el programa que verifica la lógica de Rattle.

| Cuál | De dónde viene | Qué hace |
|---|---|---|
| El listo, en la imagen | Hecho de nuevo dentro de Docker, desde el commit fijado | Solo verifica el formato de nuestros archivos `.antt` |
| El de las pruebas formales | Bazel lo construye desde el código de Rattle, en la máquina de quien la corre | Participa en las pruebas formales: 53 acciones lo usan para verificar las bibliotecas de lógica |

El listo de la mini PC no entra, porque Cargo grabó en él la carpeta personal de quien lo construyó. El de la imagen se hizo en una carpeta que no es de nadie. El compilador no tiene esa ruta: es el mismo archivo, con el mismo SHA-256.

## Lo que no prueba

**Que el compilador es honesto.** Quien corre la imagen confía en un binario que hicimos nosotros. Quien no confía en nosotros construye el suyo, desde el mismo commit, y compara el SHA-256. El compilador tampoco trae una prueba formal sobre sí mismo, como dice el [diario de la Fase 0](../journal/phase-0.es-419.md#lo-que-este-build-no-da).

## Consecuencias

- La [decisión 8](0008-proofs-run-outside-github.es-419.md) sigue vigente: las pruebas formales oficiales son las de la mini PC, y el CI no usa esta imagen.
- Una imagen que fue pública no vuelve a ser privada: quien la descargó se queda con ella.
- Pide unos 17 GiB de memoria con 4 procesos, o 19 GiB con 12, 15 GB de disco y un procesador x86-64 con AVX2.
- Cada contenedor nuevo necesita internet, porque Bazel descarga Rust, unos 800 MB, y sus propias reglas.
- Otro commit de Rattle, u otro compilador, pide otra imagen, con otra etiqueta.
