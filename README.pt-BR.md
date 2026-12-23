<p align="center">
  <img src="assets/logo.png" alt="Logo do projeto: uma cobra vermelha, amarela e preta em forma de S, balançando o chocalho" width="220">
</p>

# rattle-streaming-poc

[English](README.md) · **Português (Brasil)** · [Español (Latinoamérica)](README.es-419.md)

Uma prova de conceito: clientes Kafka e PostgreSQL escritos em [Rattle](https://github.com/anthropics/rattle), uma linguagem que prova que os programas estão corretos até o executável, lendo um fluxo real de terremotos.

**Leia no [site do projeto](https://nielsencampos.github.io/rattle-streaming-poc/pt-br/)**, com menu, busca e o diário de cada fase.

[A aposta por trás dele](docs/why.pt-BR.md) é poder confiar no código que uma IA escreve.

> [!WARNING]
> Este é um projeto de estudo. O Rattle é uma prévia de pesquisa: não tem manutenção, não passou por auditoria de segurança e não foi feito para produção. Este projeto também não.

As Fases 0 e 1 estão prontas. [O Rattle foi compilado a partir do código](docs/journal/phase-0.pt-BR.md), o primeiro programa foi provado, e o producer lê os terremotos da USGS e os publica no Kafka. O consumer, em Rattle, ainda vai chegar, então as tabelas do PostgreSQL estão vazias. Leia o [plano](docs/plan-1.0.pt-BR.md), a [arquitetura](docs/architecture.pt-BR.md), o [modelo de dados](docs/data-model.pt-BR.md), o [formato da mensagem](docs/message-format.pt-BR.md), as [decisões](docs/adr/README.pt-BR.md) e o diário das fases [0](docs/journal/phase-0.pt-BR.md) e [1](docs/journal/phase-1.pt-BR.md).

CI verde não quer dizer que as provas passaram: [elas rodam fora do GitHub](docs/adr/0008-proofs-run-outside-github.pt-BR.md), e por enquanto existe uma, [`rattle/here`](rattle/here/src/main.rt).

## Como rodar

Com o Docker e o [uv](https://docs.astral.sh/uv/), na raiz do projeto:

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

Para recomeçar do zero, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **apaga tudo** no Kafka e no PostgreSQL. Também é a saída se a primeira execução falhou ou para usar senhas novas.

## Contribuições

Este projeto é uma prova de conceito, feita para aprender. Por isso, não tem suporte, não recebe patrocínio e não aceita issues nem pull requests de fora. O repositório é um modelo: faça uma cópia e teste as suas próprias ideias. Veja [como contribuir](CONTRIBUTING.pt-BR.md), a [política de segurança](SECURITY.pt-BR.md) e o [código de conduta](CODE_OF_CONDUCT.pt-BR.md).

## Créditos

Dados de terremotos: U.S. Geological Survey (USGS), domínio público. Crédito: U.S. Geological Survey.

O código está sob a [licença MIT](LICENSE). As skills `rattle` e `antt`, em `.claude/skills`, vêm sem mudanças do [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, sob a [licença Apache 2.0](.claude/skills/rattle/LICENSE).
