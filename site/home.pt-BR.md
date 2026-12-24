# Dá para confiar no código que uma IA escreve?

[English](home.md) · **Português (Brasil)** · [Español (Latinoamérica)](home.es-419.md)

Um laboratório para descobrir, ainda em construção: um fluxo real de terremotos e programas que carregam uma prova do que fazem.

- [Ler o diário](../docs/journal/phase-0.pt-BR.md)
- [Por que este projeto](../docs/why.pt-BR.md)
- [Kafka em um disco de vinil](../docs/kafka-on-vinyl.pt-BR.md), para quem nunca trabalhou com TI

> [!WARNING]
> Este é um projeto de estudo. O Rattle é uma prévia de pesquisa: não tem manutenção, não passou por auditoria de segurança e não foi feito para produção. Este projeto também não.

## O diário

O que foi tentado, o que travou, como foi resolvido e quanto tempo levou.

- [Fase 0](../docs/journal/phase-0.pt-BR.md): o Rattle compilado a partir do código em duas máquinas, em 3 h 42 min em um mini PC com um ventilador de mesa, e a primeira prova.
- [Fase 1](../docs/journal/phase-1.pt-BR.md): o Kafka, o PostgreSQL e o producer que lê os terremotos.

## O que é

A USGS publica os terremotos do mundo todo. Um producer, em Python, lê esses dados e os envia ao Kafka. O plano é que um consumer confira cada um e o guarde no PostgreSQL, e que esse consumer e os seus clientes Kafka e PostgreSQL sejam escritos em [Rattle](https://github.com/anthropics/rattle), uma linguagem que prova que os programas estão corretos até o executável.

## Em que ponto está

As Fases 0 e 1 estão prontas. A Fase 2 é a próxima, e o [plano](../docs/plan-1.0.pt-BR.md) descreve todas.

| Fase | O que traz | Situação |
|---|---|---|
| 0 | O Rattle compilado e o primeiro programa provado | Pronta |
| 1 | O Kafka, o PostgreSQL, a mensagem e o producer | Pronta |
| 2 a 4 | Clientes Kafka e PostgreSQL, em Rattle | Não começou |
| 5 | Consumer de terremotos, em Rattle | Não começou |
| 6 | Servidor MCP, para perguntar sobre os terremotos | Não começou |
| 7 | Relatório e revisão final | Só este site |

## O que foi provado e o que não foi

**Provado:** um programa pequeno, [`rattle/here`](../rattle/here/src/main.rt), que abre uma conexão TCP, envia uma saudação e lê a resposta.

- Ele faz no máximo quatro chamadas de sistema, em ordem, e nada mais. Nunca entra em pânico.
- Se o código de saída é 0, a resposta foi a mesma saudação.

**Testado, mas não provado:** o producer, que é em Python. A primeira execução real dele publicou 1.812 terremotos no Kafka.

**Não provado:**

- Os clientes e o consumer. Eles ainda não existem, então as tabelas do PostgreSQL estão vazias.
- O compilador. O que foi compilado aqui vem sem prova sobre ele mesmo, e nós confiamos nele.
- O mundo lá fora: a rede, o Kafka e o PostgreSQL. Uma prova cobre o que o nosso código faz com o que eles respondem.

CI verde não quer dizer que as provas passaram: [elas rodam fora do GitHub](../docs/adr/0008-proofs-run-outside-github.pt-BR.md).

## Créditos

Dados de terremotos: U.S. Geological Survey (USGS), domínio público. Crédito: U.S. Geological Survey.

O código está no [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), sob a [licença MIT](../LICENSE), e o [README](../README.pt-BR.md) diz como rodar.
