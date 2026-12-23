# rattle-streaming-poc

[English](README.md) · **Português (Brasil)** · [Español (Latinoamérica)](README.es-419.md)

Uma prova de conceito: clientes Kafka e PostgreSQL escritos em [Rattle](https://github.com/anthropics/rattle), uma linguagem que prova que os programas estão corretos até o executável, lendo um fluxo real de terremotos.

> [!WARNING]
> Este é um projeto de estudo. O Rattle é uma prévia de pesquisa: não tem manutenção, não passou por auditoria de segurança e não foi feito para produção. Este projeto também não.

Nada roda ainda: a Fase 1, a infraestrutura e o producer, está em andamento. Leia o [plano](docs/plan-1.0.pt-BR.md), a [arquitetura](docs/architecture.pt-BR.md), as [decisões](docs/adr/README.pt-BR.md) e o [diário](docs/journal/phase-1.pt-BR.md).

CI verde não quer dizer que as provas passaram: [elas rodam fora do GitHub](docs/adr/0008-proofs-run-outside-github.pt-BR.md), e ainda não existe nenhuma.

Dados de terremotos: U.S. Geological Survey (USGS), domínio público. Crédito: U.S. Geological Survey.

O código está sob a [licença MIT](LICENSE).
