# Diario de la Fase 0: el reconocimiento

[English](phase-0.md) · [Português (Brasil)](phase-0.pt-BR.md) · **Español (Latinoamérica)**

Qué se intentó, qué se trabó, cómo se resolvió y cuánto tiempo llevó. El trabajo lo hace un asistente de IA, así que los tiempos son suyos, excepto los del mini PC.

## Compilar Rattle

23/12/2026. Rattle no tiene versión publicada, ni tag, ni binario listo: todos sus paquetes son `v0.0.0`, y hay un solo commit. Por eso, el primer paso es construir el compilador desde el código, algo que su README estima en 4 a 6 horas, con 12 núcleos y 32 GiB de memoria.

Dos máquinas compilaron el mismo commit, `3237c1496bb7566637d2bacf51c67d8c984d4e56`:

| | Contenedor en la nube | Mini PC del responsable |
|---|---|---|
| Procesador | 4 núcleos | Ryzen 5 7430U, 6 núcleos y 12 hilos |
| Memoria | 15 GiB, más 16 GiB de swap | 61 GiB |
| Disco libre | 36 GB | más de 300 GB |
| Procesos a la vez | 2, y 3 desde las 18:18 UTC | 10 |
| Inicio | 16:21:29 UTC | 18:20:54 UTC |
| Stage 0, el build de AnTT con Cargo | 18 min 11 s | 13 min 08 s |
| Stage 0, completo | cerca de 19 minutos | 13 min 44 s |
| Stage 1, sintaxis y nombres | cerca de 52 minutos | 43 min 00 s |
| Stage 1, 2.679 lotes de MIR | cerca de 2 horas | menos de una hora |
| Stage 1, completo | cerca de 4 h 29 min | 2 h 17 min 32 s |
| Stage 2, el compilador entero por primera vez | cerca de 40 minutos | 54 min 13 s |
| Stage 3, ese compilador construye uno más rápido | cerca de 7 min 30 s | 12 min 16 s |
| Stage 4, el más rápido se reconstruye, optimizado | cerca de 5 minutos | 3 min 06 s |
| Stage 5, una vez más, para comparar con el stage 4 | cerca de 2 min 30 s | 1 min 57 s |
| **Todo** | **5 h 42 min 33 s** | **3 h 42 min 48 s** |
| Máximo de memoria, con una lectura cada 30 segundos | 6,8 GiB, en el stage 0 | no se midió |

Las dos terminaron con el mismo compilador, byte por byte. Tiene 107 MiB, y su SHA-256 es:

```text
f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
```

Así, cualquier persona puede compilar el commit fijado y verificar si tiene el compilador usado aquí.

Los logs están aquí como salieron, solo con la carpeta personal reemplazada por `~`: el build en el [mini PC](logs/bootstrap-mini-pc.txt) y sus [horarios](logs/times-mini-pc.txt), el build en el [contenedor](logs/bootstrap-container.txt) y su [memoria](logs/memory-container.txt). En los horarios del mini PC, los stages 0 y 1 tienen la hora en que se encendió el reloj, y no la suya.

El mismo build se midió dos veces: en una máquina mediana y en una con pocos recursos, por debajo de lo que pide el README. No es una comparación limpia, ya que el procesador, la memoria y el número de procesos cambian todos a la vez. Muestra lo que un desarrollador puede esperar de cada una.

**En el papel, el contenedor no alcanzaba.** El README pide 12 núcleos y 32 GiB de memoria. El contenedor tenía 4 núcleos y 15 GiB, y corrió solo 2 procesos a la vez durante la mayor parte del build. Aun así, terminó en 5 h 42 min, dentro de las 4 a 6 horas que el README da para la máquina más grande. El mayor uso de memoria visto fue de 6,8 GiB. Es un solo build, en una sola máquina, así que muestra que se puede hacer, y no que siempre funciona.

La diferencia depende de la etapa. Los nombres van un módulo a la vez, así que más núcleos ayudan poco: 43 minutos contra 52. Las piezas del primer ejecutable corren en paralelo: cerca de 22 por minuto contra 8, en lecturas cortas. En el stage 2, la máquina más pequeña fue la más rápida: 40 minutos contra 54. Cargo tardó más en ella, 17 min 50 s contra 12 min 54 s, así que ganó en los módulos, con cerca de 22 minutos contra 41. El motivo no se midió. Dos miradas al mini PC durante el stage 3, con cinco minutos entre ellas, dejan la pregunta abierta. El procesador tenía cerca de 30% de uso, a 4,14 y después a 3,90 GHz, lo que indica un trabajo que corre casi todo en fila. Pero la temperatura quedó fija entre 84 y 85 °C mientras la carga subía y bajaba, como quedaría si la máquina se contuviera en un límite. Así que el calor también puede contar.

El contenedor es temporal y solo sirvió para el reconocimiento. El mini PC guarda el compilador para las Fases 2 a 5.

![El mini PC de pie sobre una caja de plástico negra, con una malla de metal en el costado y un pequeño ventilador de mesa detrás, con la pantalla en 100](img/mini-pc.jpg)

La máquina mediana, con su sistema de refrigeración: un ventilador portátil de mesa. Estuvo en el nivel 1 hasta el comienzo del stage 3 y en 100 desde entonces, así que los tiempos posteriores no son en las mismas condiciones. La temperatura pasó de 85 a 84 °C. Con el build terminado y el ventilador todavía en 100, bajó a 63 °C, a 4,34 GHz y con 7% del procesador en uso.

## Qué se trabó y cómo se resolvió

- **Menos memoria de la que pide el README.** El contenedor tiene la mitad. El build se reinició con 2 procesos, 16 GiB de swap y ningún otro contenedor al lado. El swap nunca se usó.
- **Sitios bloqueados.** La red del contenedor rechaza `releases.bazel.build` y `bcr.bazel.build`. Bazelisk acepta en su lugar las copias oficiales en GitHub. El responsable tuvo que permitir el feed del USGS y el sitio de LanguageTool.
- **El silencio es normal, pero no lo parece.** La etapa MIR llevó casi 2 horas en el contenedor y no escribió nada en el log mientras avanzaba. La barra de progreso se hizo a mano: `ls build/stage1/bootstrap.work | grep -cE '^Mir[0-9]+$'` cuenta los lotes terminados, de un total de 2.679.
- **Una estimación equivocada.** Con 348 lotes pendientes, el asistente habló de 20 minutos, por el ritmo hasta ahí. Llevó poco más de 30, porque los últimos lotes son los más pesados.
- **Líneas que asustan y son normales.** El stage 1 imprime 146 líneas `skipped` y 10 `not compiled`. El primer compilador es provisional y no conoce el lenguaje entero. Rattle guarda las listas de lo que espera, `bootstrap/skipped` y `bootstrap/uncompiled`, y el build se detiene si aparece algo fuera de ellas.

## Las primeras pruebas formales

En el contenedor, con 3 procesos, a partir del compilador terminado.

**Programas del propio Rattle.** `tests/programs/cat`, que copia lo que lee, llevó 8 min 20 s. Casi todo fue la lógica y la biblioteca estándar, que solo se verifican una vez. Después, el programa corrió y copió una línea. Tres de sus ejemplos más grandes, `chunks`, `rounding` y `zlib`, se probaron juntos en 2 min 36 s después de eso. No se ejecutaron.

**La nuestra.** [`rattle/here`](../../rattle/here/src/main.rt) abre una conexión TCP, dice `I'm here, World!` y sale con 0 solo si vuelven los mismos bytes. Nada de `hello, world`: este tuvo que probar que estaba aquí. La prueba dice dos cosas:

- El programa hace esas cuatro llamadas al sistema, en ese socket, en ese orden, y nada más. Nunca entra en pánico.
- Si el código de salida es 0, la respuesta fue el saludo.

Llevó cerca de ocho rondas y diez minutos, con pocos segundos cada una después de verificada la biblioteca:

1. La primera ronda se detuvo en la especificación, por un error de sintaxis en ella.
2. La segunda probó todo sola, menos el significado del código de salida 0.
3. El resto fue para eso. Necesitó dos lemas cortos sobre listas y uno del propio Rattle, `only_own`: las llamadas que `main` conoce son todas las llamadas del programa.

Al principio, el mensaje era `ping`. Reemplazarlo por el saludo cambió algunos números en la prueba, y ninguno de sus pasos.

| Parte | Líneas |
|---|---|
| Programa | 44 |
| Especificación | 51 |
| Prueba | 63 |

Después, el programa encontró una red real, con [`check_here.py`](../../scripts/check_here.py): un servidor que repite, uno que miente, uno que se detiene a la mitad y ninguno. Los códigos de salida fueron 0, 5, 4 y 2, como debían ser.

El programa también se rompió a propósito, de tres maneras: código de salida 0 para cualquier respuesta, otro mensaje y un `write` de más. Con la misma especificación y la misma prueba, ninguno pasó.

Lo que la prueba no dice: que un servidor responde, o que una lectura parcial se intenta de nuevo. Un cliente que hace eso es el trabajo de la Fase 3.

Así que la [decisión 1](../adr/0001-raw-system-calls-and-pure-codecs.es-419.md) sigue en pie: se puede probar formalmente TCP con llamadas al sistema directas.

**Qué aprendimos para las próximas fases:**

- Cada módulo de Bazel que usa Rattle verifica la biblioteca entera de nuevo, porque la ve con otro nombre. El proyecto tiene uno solo, `rattle/`. Con la caché en disco de Bazel, su siguiente build llevó 16 segundos.
- `bazel run //here:here.dev` dice qué falta probar, en segundos. Solo `bazel build //here` da un veredicto.

## Lo que este build no da

El script termina con `no theorem covers it`: el compilador construido así no viene con una prueba sobre sí mismo. Lo que nuestras pruebas dicen de nuestro código depende de confiar en ese build.

## Lo que queda abierto

Si conviene publicar el compilador terminado, para que nadie tenga que esperar horas. Tiene 107 MiB, así que cabe en una release o en una imagen de contenedor. Debe llevar la licencia de Rattle, y cualquiera puede descargarlo y comparar el SHA-256 con el de su propio build. Si una máquina de GitHub logra probar nuestro código con él, la [decisión 8](../adr/0008-proofs-run-outside-github.es-419.md) cambia. Esto no se intentó.
