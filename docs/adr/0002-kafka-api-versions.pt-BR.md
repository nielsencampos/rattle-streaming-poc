# 2. Uma API flexível do Kafka e três simples

[English](0002-kafka-api-versions.md) · **Português (Brasil)** · [Español (Latinoamérica)](0002-kafka-api-versions.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O Kafka 4.4.0 aceita ApiVersions de 0 a 5, Metadata de 0 a 13, ListOffsets de 1 a 11 e Fetch de 4 a 18. As versões mais novas são "flexíveis": têm tamanhos compactos e tagged fields, então há mais a provar.

## Opções

- **A menor de cada: 0, 0, 1 e 4.** O mínimo de código. Nenhum tagged field seria lido.
- **A maior de cada.** Ids de tópico, sessões de fetch e épocas do líder, que um consumer de uma única partição não precisa.
- **A menor que ajuda: 3, 4, 1 e 4.**

## Decisão

ApiVersions v3, Metadata v4, ListOffsets v1 e Fetch v4. A ApiVersions v3 é flexível, então as provas sobre tagged fields servem a uma mensagem real. A Metadata v4 permite ao cliente dizer que um tópico inexistente não deve ser criado. As outras duas são as menores que o broker aceita.

## Consequências

- O cabeçalho da resposta de ApiVersions é sempre da versão 0, mesmo quando o corpo é flexível. É um caso especial no código.
- Um tagged field desconhecido é pulado, nunca é um erro.
- O cliente confere as faixas que o broker anuncia e para com uma mensagem clara se faltar uma das nossas.
- Um Kafka futuro pode remover essas versões, como o 4.0 fez com outras mais antigas.
