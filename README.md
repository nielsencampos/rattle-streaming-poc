# rattle-streaming-poc

**English** · [Português (Brasil)](README.pt-BR.md) · [Español (Latinoamérica)](README.es-419.md)

A proof of concept: Kafka and PostgreSQL clients written in [Rattle](https://github.com/anthropics/rattle), a language that proves programs correct down to the executable, reading a real stream of earthquakes.

> [!WARNING]
> This is a study project. Rattle is a research preview: it is not maintained, not security audited and not meant for production. Neither is this.

Nothing runs yet: Phase 1, the infrastructure and the producer, is under way. Read the [plan](docs/plan-1.0.md), the [architecture](docs/architecture.md), the [decisions](docs/adr/README.md) and the [journal](docs/journal/phase-1.md).

A green CI does not mean that the proofs passed: [they run outside GitHub](docs/adr/0008-proofs-run-outside-github.md), and there are none yet.

Earthquake data: U.S. Geological Survey (USGS), public domain. Credit: U.S. Geological Survey.

The code is under the [MIT license](LICENSE).
