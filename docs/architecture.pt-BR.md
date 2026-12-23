# Arquitetura

[English](architecture.md) · **Português (Brasil)** · [Español (Latinoamérica)](architecture.es-419.md)

Como as partes se encaixam. Esta página cresce a cada pull request e diz o que já existe e o que ainda é plano.

## Contexto

```mermaid
flowchart LR
    usgs["USGS<br/>feeds públicos de terremotos"]
    poc["<b>rattle-streaming-poc</b><br/>lê, confere e guarda os terremotos"]
    assistant["Assistente de IA<br/>pergunta sobre os terremotos"]

    usgs -->|"GeoJSON por HTTPS"| poc
    assistant -->|"MCP, só leitura"| poc
```

A USGS publica cada terremoto e o altera depois, quando uma pessoa o revisa. O projeto acompanha essas mudanças, guarda a versão atual de cada evento e responde a perguntas sobre eles.

## O que existe hoje

| Parte | Escrita em | Fase | Situação |
|---|---|---|---|
| Checagens dos textos e dos docs | Python | 1 | Pronta |
| Kafka, PostgreSQL e as tabelas | Docker e SQL | 1 | Planejada |
| Producer | Python | 1 | Planejada |
| Clientes Kafka e PostgreSQL | Rattle | 2 a 4 | Planejada |
| Consumer | Rattle | 5 | Planejada |
| Servidor MCP | Python | 6 | Planejada |

Os motivos de cada escolha estão nas [decisões](adr/README.pt-BR.md), e a ordem do trabalho está no [plano](plan-1.0.pt-BR.md).
