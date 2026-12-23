<p align="center">
  <img src="assets/logo.png" alt="Logo del proyecto: una serpiente roja, amarilla y negra en forma de S, que agita su cascabel" width="220">
</p>

# rattle-streaming-poc

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español (Latinoamérica)**

Una prueba de concepto: clientes de Kafka y PostgreSQL escritos en [Rattle](https://github.com/anthropics/rattle), un lenguaje que prueba que los programas son correctos hasta el ejecutable, leyendo un flujo real de terremotos.

**Léelo en el [sitio del proyecto](https://nielsencampos.github.io/rattle-streaming-poc/es-419/)**, con menú, búsqueda y el diario de cada fase.

[Por qué este proyecto](docs/why.es-419.md) cuenta la apuesta detrás de él: confiar en el código que escribe una IA.

> [!WARNING]
> Este es un proyecto de estudio. Rattle es una versión preliminar de investigación: no tiene mantenimiento, no pasó por una auditoría de seguridad y no está hecho para producción. Este proyecto tampoco.

Las Fases 0 y 1 están listas. [Rattle se compiló desde el código](docs/journal/phase-0.es-419.md), se probó el primer programa, y el producer lee los terremotos del USGS y los publica en Kafka. El consumer, en Rattle, todavía está por llegar, así que las tablas de PostgreSQL están vacías. Lee el [plan](docs/plan-1.0.es-419.md), la [arquitectura](docs/architecture.es-419.md), el [modelo de datos](docs/data-model.es-419.md), el [formato del mensaje](docs/message-format.es-419.md), las [decisiones](docs/adr/README.es-419.md) y el diario de las fases [0](docs/journal/phase-0.es-419.md) y [1](docs/journal/phase-1.es-419.md).

Un CI en verde no significa que las pruebas formales pasaron: [corren fuera de GitHub](docs/adr/0008-proofs-run-outside-github.es-419.md), y por ahora hay una, [`rattle/here`](rattle/here/src/main.rt).

## Cómo correrlo

Con Docker y [uv](https://docs.astral.sh/uv/), en la raíz del proyecto:

```bash
cp .env.example .env    # then change the passwords in it
docker compose --env-file .env -f docker/docker-compose.yml up --detach --wait
docker compose --env-file .env -f docker/docker-compose.yml run --rm create-topic
cd python
uv sync
uv run --env-file ../.env alembic upgrade head
uv run --env-file ../.env produce --once           # each feed once; without --once, until Ctrl+C
uv run --env-file ../.env show-messages --last 5   # what is in the topic
```

Para empezar de cero, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **borra todo** en Kafka y en PostgreSQL. También es la salida si el primer arranque falló o para usar contraseñas nuevas.

## Contribuciones

Este proyecto es una prueba de concepto, hecha para aprender. Por eso, no tiene soporte, no recibe patrocinio y no acepta issues ni pull requests externos. El repositorio es una plantilla: haz una copia y prueba tus propias ideas. Mira [cómo contribuir](CONTRIBUTING.es-419.md), la [política de seguridad](SECURITY.es-419.md) y el [código de conducta](CODE_OF_CONDUCT.es-419.md).

## Créditos

Datos de terremotos: U.S. Geological Survey (USGS), dominio público. Crédito: U.S. Geological Survey.

El código está bajo la [licencia MIT](LICENSE). Las skills `rattle` y `antt`, en `.claude/skills`, vienen sin cambios de [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, bajo la [licencia Apache 2.0](.claude/skills/rattle/LICENSE).
