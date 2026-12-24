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
| `here` | 0 | 44 | 51 | 63 | 3 s | unos 8 |
| `wire` | 2 | 296, y 189 de pruebas | 101 | 140 | 4 s | unos 23, y 17 roturas a propósito |
