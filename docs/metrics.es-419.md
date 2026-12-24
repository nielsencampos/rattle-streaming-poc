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
| `crc32c` | 2 | 69, y 55 de pruebas | 48 | 197 | 3 s | unos 20, y 11 roturas a propósito |
| `codec` | 2 | 1.554, y 1.432 de pruebas | 1.063 | 2.047 | 15 s | unos 140, y 54 roturas a propósito |
