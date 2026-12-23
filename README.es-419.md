# rattle-streaming-poc

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español (Latinoamérica)**

Una prueba de concepto: clientes de Kafka y PostgreSQL escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable, leyendo un flujo real de terremotos.

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

Todavía no corre nada: la Fase 1, la infraestructura y el producer, está en marcha. Lee el [plan](docs/plan-1.0.es-419.md), la [arquitectura](docs/architecture.es-419.md), las [decisiones](docs/adr/README.es-419.md) y el [diario](docs/journal/phase-1.es-419.md).

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](docs/adr/0008-proofs-run-outside-github.es-419.md), y todavía no hay ninguna.

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está bajo la [licencia MIT](LICENSE).
