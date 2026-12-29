# 8. Las pruebas formales corren fuera de GitHub

[English](0008-proofs-run-outside-github.md) · [Português (Brasil)](0008-proofs-run-outside-github.pt-BR.md) · **Español (Latinoamérica)**

**Aceptada**, el 23/12/2026 · [Todas las decisiones](README.es-419.md)

## Contexto

Rattle no tiene un binario listo. Su README pide 32 GiB de memoria y habla de 4 a 6 horas en 12 núcleos para compilar el compilador, y pide 16 GiB para usarlo.

## Opciones

- **Compilar el compilador en el CI.** Demasiado grande para las máquinas gratuitas.
- **Publicar nuestro binario del compilador y descargarlo en el CI.** Es posible, pero todos tendrían que confiar en un binario hecho por nosotros.
- **Correr las pruebas en la máquina que tiene el compilador** y mostrar el resultado en el pull request.

## Decisión

Las pruebas corren donde se compiló el compilador. El pull request trae el comando, la salida, el commit de Rattle y el SHA-256 del compilador. En GitHub, el CI revisa el Python, los docs y el sitio.

## Consecuencias

- Un CI en verde no significa que las pruebas pasaron. El README y cada pull request lo dicen.
- Quien revisa debe confiar en la salida pegada o correrla de nuevo.
- Cualquier persona puede repetirlo desde el commit fijado, con memoria y tiempo suficientes.
- Si aparece un binario oficial, esta decisión se debe volver a tomar.
- Una imagen con el compilador listo, para quien quiere repetir las pruebas formales, llegó en la Fase 5: [decisión 63](0063-an-image-with-the-compiler.es-419.md).
- Desde la Fase 5, el CI también verifica el Go, y prueba las imágenes públicas en Rattle. Las pruebas formales siguen fuera.

## Medido de nuevo, el 24/12/2026

Al final de la Fase 2, todo lo que `scripts/check_rattle.sh` prueba y testea corrió desde cachés vacíos, con 4 procesos, como lo correría un CI. Llevó unos 6 minutos, con un pico de 16 GiB de memoria, sumando todos los procesos, y 15 GiB de disco. Un `runner` estándar de GitHub para un repositorio público tiene 16 GB de memoria y 14 GB de disco, así que las pruebas no caben ahí. El [diario de la Fase 2](../journal/phase-2.es-419.md) tiene los números.

El mantenedor mantuvo esta decisión. Un `runner` propio, en la mini PC que tiene el compilador, cabría, pero el repositorio es público: un pull request de afuera podría correr su código en esa máquina.
