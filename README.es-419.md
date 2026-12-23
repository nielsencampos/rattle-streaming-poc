# rattle-streaming-poc

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español (Latinoamérica)**

Una prueba de concepto: clientes de Kafka y PostgreSQL escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable, leyendo un flujo real de terremotos.

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

La Fase 1, la infraestructura y el producer, está en marcha: Kafka y PostgreSQL ya corren, y nada publica terremotos todavía. Lee el [plan](docs/plan-1.0.es-419.md), la [arquitectura](docs/architecture.es-419.md), el [modelo de datos](docs/data-model.es-419.md), las [decisiones](docs/adr/README.es-419.md) y el [diario](docs/journal/phase-1.es-419.md).

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](docs/adr/0008-proofs-run-outside-github.es-419.md), y todavía no hay ninguna.

## Cómo correrlo

Con Docker y [uv](https://docs.astral.sh/uv/), en la raíz del proyecto:

```bash
cp .env.example .env    # then change the passwords in it
docker compose --env-file .env -f docker/docker-compose.yml up --detach --wait
docker compose --env-file .env -f docker/docker-compose.yml run --rm create-topic
cd python
uv sync
uv run --env-file ../.env alembic upgrade head
```

Para empezar de cero, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **borra todo** en Kafka y en PostgreSQL. También es la salida si el primer arranque falló o para usar contraseñas nuevas.

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está bajo la [licencia MIT](LICENSE).
