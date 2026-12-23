# rattle-streaming-poc

**English** · [Português (Brasil)](README.pt-BR.md) · [Español (Latinoamérica)](README.es-419.md)

A proof of concept: Kafka and PostgreSQL clients written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable, reading a real stream of earthquakes.

> [!WARNING]
> This is a study project. Rattle is a research preview: it is not maintained, not security audited and not meant for production. Neither is this.

Phase 1, the infrastructure and the producer, is under way: Kafka and PostgreSQL already run, and nothing publishes earthquakes yet. Read the [plan](docs/plan-1.0.md), the [architecture](docs/architecture.md), the [data model](docs/data-model.md), the [decisions](docs/adr/README.md) and the [journal](docs/journal/phase-1.md).

A green CI does not mean that the proofs passed: [they run outside GitHub](docs/adr/0008-proofs-run-outside-github.md), and there are none yet.

## Run it

With Docker and [uv](https://docs.astral.sh/uv/), from the root of the project:

```bash
cp .env.example .env    # then change the passwords in it
docker compose --env-file .env -f docker/docker-compose.yml up --detach --wait
docker compose --env-file .env -f docker/docker-compose.yml run --rm create-topic
cd python
uv sync
uv run --env-file ../.env alembic upgrade head
```

To start again from nothing, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **deletes everything** in Kafka and PostgreSQL. It is also the way out if the first start failed, or to use new passwords.

## Credits

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is under the [MIT license](LICENSE).
