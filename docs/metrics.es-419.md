# Métricas de las pruebas

[English](metrics.md) · [Português (Brasil)](metrics.pt-BR.md) · **Español (Latinoamérica)**

Cuánto llevó escribir y probar cada módulo de `rattle/`. Cada pull request que cambia un módulo actualiza su línea, y el [diario](journal/phase-2.es-419.md) cuenta la historia detrás de los números.

## Cómo se cuenta

- **Programa:** las líneas de `src/`, con los contratos, que son parte del código.
- **Especificación:** las líneas de `specs/`, las definiciones que usan los contratos.
- **Prueba:** las líneas de `proofs/` y `lemmas/`.
- **Líneas** contadas por `wc -l`, así que los comentarios y las líneas en blanco también cuentan.
- **Los programas auxiliares,** que solo usan las pruebas, cuentan como líneas de prueba del módulo al que sirven, y sus demostraciones como las de él. `consumer/program` y `mcp/program` son el propio consumer y el propio servidor MCP, así que cuentan como programa.
- **Totales:** las líneas con el total son del final de cada fase, y no cambian después. La línea de un módulo es de ahora, así que la suma de los módulos no da los totales.
- **Build:** el tiempo de `bazel build` del módulo en la mini PC, con la biblioteca estándar ya en la caché de Bazel. Con la caché vacía, la biblioteca suma unos 5 min 40 s al primer build.
- **Intentos:** las ejecuciones de `bazel run //PAQUETE:NOMBRE.dev` y `bazel build` hasta que el build pasó.

## Por módulo

| Módulo | Fase | Programa | Especificación | Prueba | Build | Intentos |
|---|---|---|---|---|---|---|
| `here` | 0 | 64 | 53 | 70 | 3 s | unos 8 |
| `wire` | 2 | 632, y 253 de pruebas | 120 | 159 | 4 s | unos 23, y 17 roturas a propósito |
| `crc32c` | 2 | 87, y 55 de pruebas | 48 | 196 | 3 s | unos 20, y 11 roturas a propósito |
| `codec` | 2 | 2.494, y 1.957 de pruebas | 1.389 | 2.500 | 17 s | unos 165, y 73 roturas a propósito |
| Fase 2, en total | 2 | 2.406, y 2.041 de pruebas | 1.517 | 2.809 | 5 min 56 s con cachés vacíos, con 4 procesos | unos 200, y 95 roturas a propósito |
| `client` | 3 | 2.693, y 1.210 de pruebas | 1.190 | 2.896 | 13 s | unos 168, y 195 roturas a propósito |
| Fase 3, en total | 3 | 2.538, y 968 de pruebas | 1.670 | 4.979 | 6 min 21 s con cachés vacíos, con 4 procesos, y con la Fase 2 | unos 160, y 182 roturas a propósito |
| `line` | 4 | 848, y 30 de pruebas | 533 | 2.163 | 4 s | 3, y 6 roturas a propósito |
| `pg_codec` | 4 | 1.104, y 721 de pruebas | 653 | 513 | 7 s | unos 27, y 24 roturas a propósito |
| `session` | 4 | 1.154, y 1.094 de pruebas | 500 | 1.500 | 9 s | unos 34, y 40 roturas a propósito |
| `pg_client` | 4 | 1.194, y 529 de pruebas | 650 | 1.606 | 5 s | unos 50, y 61 roturas a propósito |
| Fase 4a, en total | 4 | 2.813, y 1.695 de pruebas | 2.110 | 4.972 | 7 min 24 s con cachés vacíos, con 4 procesos, y con las Fases 2 y 3 | unos 70, y 72 roturas a propósito |
| `scram` | 4 | 1.035, y 479 de pruebas | 430 | 1.115 | 12 s | unos 37, y 66 roturas a propósito |
| Fase 4, en total | 4 | 3.827, y 2.431 de pruebas | 2.732 | 6.739 | 7 min 33 s con cachés vacíos, con 4 procesos, y con las Fases 2 y 3 | unos 140, y 173 roturas a propósito |
| `log` | 5 | 394, y 799 de pruebas | 245 | 745 | 4 s | unos 18, y 31 roturas a propósito |
| `event` | 5 | 780, y 3.708 de pruebas | 507 | 1.277 | 4 s | unos 34, y 105 roturas a propósito |
| `consumer` | 5 | 3.771, y 2.503 de pruebas | 997 | 2.482 | 11 s | unos 116, y 177 roturas a propósito |
| Fase 5, en total | 5 | 4.938, y 7.010 de pruebas | 1.744 | 4.445 | 7 min 42 s con cachés vacíos, con 12 procesos, y con las Fases 2 a 4 | unos 157, y 311 roturas a propósito |
| `json` | 6 | 1.316, y 1.708 de pruebas | 792 | 4.295 | 9 s | unos 100, y 103 roturas a propósito |
| `tremor_mcp` | 6 | 934, y 2.854 de pruebas | 584 | 391 | 6 s | unos 20, y 96 roturas a propósito |
| `mcp` | 6 | 3.281, y 491 de pruebas | 1.368 | 2.145 | 10 s | unos 111, y 110 roturas a propósito |
| Fase 6, en total | 6 | 5.531, y 5.053 de pruebas | 2.744 | 6.831 | 8 min 52 s después de un `bazel clean`, con 12 procesos, y con las Fases 2 a 5 | unos 231, y 309 roturas a propósito |

Hasta la Fase 4, `line` era una parte de `client`, así que la línea de la Fase 3 cuenta los dos, como eran al final de ella. Los intentos que `line` necesitó entonces están en los de `client`. La línea de la Fase 4a también cuenta `line`, y 4 roturas a propósito que están en las de `client`. La línea de la Fase 4 cuenta todo de las dos partes, y cada rotura a propósito una sola vez, aunque esté en las líneas de dos módulos. Las líneas de las Fases 5 y 6 son la suma de los tres módulos de cada una: lo que una fase cambió en los más antiguos está en las líneas de ellos.
