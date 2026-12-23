<p align="center">
  <img src="assets/logo.png" alt="Logo of the project: a red, yellow and black snake in the shape of an S, shaking its rattle" width="220">
</p>

# rattle-streaming-poc

**English** · [Português (Brasil)](README.pt-BR.md) · [Español (Latinoamérica)](README.es-419.md)

A proof of concept: Kafka and PostgreSQL clients written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable, reading a real stream of earthquakes.

**Read it on the [site of the project](https://nielsencampos.github.io/rattle-streaming-poc/)**, with a menu, a search and the journal of each phase.

[Why this project](docs/why.md) tells the bet behind it: trusting code that an AI writes.

> [!WARNING]
> This is a study project. Rattle is a research preview: it is not maintained, not security audited and not meant for production. Neither is this.

Phases 0 and 1 are done. [Rattle was built from source](docs/journal/phase-0.md), the first program was proved, and the producer reads the earthquakes of the USGS and publishes them in Kafka. The consumer, in Rattle, is still to come, so the tables of PostgreSQL are empty. Read the [plan](docs/plan-1.0.md), the [architecture](docs/architecture.md), the [data model](docs/data-model.md), the [message format](docs/message-format.md), the [decisions](docs/adr/README.md) and the journal of phases [0](docs/journal/phase-0.md) and [1](docs/journal/phase-1.md).

A green CI does not mean that the proofs passed: [they run outside GitHub](docs/adr/0008-proofs-run-outside-github.md), and so far there is one, [`rattle/here`](rattle/here/src/main.rt).

## Run it

With Docker and [uv](https://docs.astral.sh/uv/), from the root of the project:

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

To start again from nothing, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **deletes everything** in Kafka and PostgreSQL. It is also the way out if the first start failed, or to use new passwords.

## Contributing

This is a proof of concept, made to learn. So there is no support, no sponsorship, and no issues or pull requests from outside. It is a template: take a copy and run your own experiments. See [contributing](CONTRIBUTING.md), the [security policy](SECURITY.md) and the [code of conduct](CODE_OF_CONDUCT.md).

## Credits

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is under the [MIT license](LICENSE). The skills `rattle` and `antt`, in `.claude/skills`, come unchanged from [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, under the [Apache License 2.0](.claude/skills/rattle/LICENSE).
