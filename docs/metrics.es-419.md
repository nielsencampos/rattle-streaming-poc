# Métricas de las pruebas

[English](metrics.md) · [Português (Brasil)](metrics.pt-BR.md) · **Español (Latinoamérica)**

Cuánto llevó escribir y probar cada módulo de `rattle/`. Cada pull request que cambia un módulo actualiza su línea, y el [diario](journal/phase-2.es-419.md) cuenta la historia detrás de los números.

## Cómo se cuenta

- **Programa:** las líneas de `src/`, con los contratos, que son parte del código.
- **Especificación:** las líneas de `specs/`, las definiciones que usan los contratos.
- **Prueba:** las líneas de `proofs/` y `lemmas/`.
- **Líneas** contadas por `wc -l`, así que los comentarios y las líneas en blanco también cuentan.
- **Build:** el tiempo de `bazel build` del módulo en la mini PC, con la biblioteca estándar ya en la caché de Bazel. Con la caché vacía, la biblioteca suma unos 5 min 40 s al primer build.
- **Intentos:** las ejecuciones de `bazel run //PAQUETE:NOMBRE.dev` y `bazel build` hasta que el build pasó.

## Por módulo

| Módulo | Fase | Programa | Especificación | Prueba | Build | Intentos |
|---|---|---|---|---|---|---|
| `here` | 0 | 57 | 53 | 70 | 3 s | unos 8 |
| `wire` | 2 | 459, y 238 de pruebas | 120 | 159 | 4 s | unos 23, y 17 roturas a propósito |
| `crc32c` | 2 | 69, y 55 de pruebas | 48 | 196 | 3 s | unos 20, y 11 roturas a propósito |
| `codec` | 2 | 1.936, y 1.815 de pruebas | 1.389 | 2.500 | 17 s | unos 165, y 71 roturas a propósito |
| Fase 2, en total | 2 | 2.406, y 2.041 de pruebas | 1.517 | 2.809 | 5 min 56 s con cachés vacíos, con 4 procesos | unos 200, y 95 roturas a propósito |
| `client` | 3 | 2.076, y 968 de pruebas | 1.189 | 2.896 | 13 s | unos 168, y 195 roturas a propósito |
| Fase 3, en total | 3 | 2.538, y 968 de pruebas | 1.670 | 4.979 | 6 min 21 s con cachés vacíos, con 4 procesos, y con la Fase 2 | unos 160, y 182 roturas a propósito |
| `line` | 4 | 588 | 533 | 2.163 | 4 s | 3, y 6 roturas a propósito |
| `pg_codec` | 4 | 807, y 688 de pruebas | 653 | 513 | 7 s | unos 27, y 24 roturas a propósito |
| `session` | 4 | 919, y 984 de pruebas | 500 | 1.506 | 9 s | unos 34, y 40 roturas a propósito |
| `pg_client` | 4 | 832, y 354 de pruebas | 629 | 1.442 | 5 s | unos 41, y 50 roturas a propósito |
| Fase 4a, en total | 4 | 2.813, y 1.695 de pruebas | 2.110 | 4.972 | 7 min 24 s con cachés vacíos, con 4 procesos, y con las Fases 2 y 3 | unos 70, y 72 roturas a propósito |
| `scram` | 4 | 712, y 461 de pruebas | 430 | 1.115 | 12 s | unos 37, y 66 roturas a propósito |
| Fase 4, en total | 4 | 3.827, y 2.431 de pruebas | 2.732 | 6.739 | 7 min 33 s con cachés vacíos, con 4 procesos, y con las Fases 2 y 3 | unos 140, y 173 roturas a propósito |
| `log` | 5 | 295, y 751 de pruebas | 245 | 740 | 4 s | unos 18, y 31 roturas a propósito |
| `event` | 5 | 610, y 3.616 de pruebas | 507 | 1.279 | 4 s | unos 34, y 105 roturas a propósito |
| `consumer` | 5 | 2.870, y 2.004 de pruebas | 992 | 2.402 | 11 s | unos 105, y 160 roturas a propósito |

Hasta la Fase 4, `line` era una parte de `client`, así que la línea de la Fase 3 cuenta los dos, como eran al final de ella. Los intentos que `line` necesitó entonces están en los de `client`. La línea de la Fase 4a también cuenta `line`, y 4 roturas a propósito que están en las de `client`. La línea de la Fase 4 cuenta todo de las dos partes, y cada rotura a propósito una sola vez, aunque esté en las líneas de dos módulos.
