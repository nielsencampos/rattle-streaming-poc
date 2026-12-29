<p align="center">
  <img src="assets/logo-outline.png" alt="Logo do projeto: uma cobra vermelha, amarela e preta em forma de S, balançando o chocalho" width="220">
</p>

# rattle-streaming-poc

[English](README.md) · **Português (Brasil)** · [Español (Latinoamérica)](README.es-419.md)

> **Não confie no código. Faça ele se provar.**

[![CI](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/nielsencampos/rattle-streaming-poc/actions/workflows/ci.yml)
[![Rattle](https://img.shields.io/badge/Rattle-3237c14-c8102e)](https://github.com/anthropics/rattle)
[![Python 3.15](https://img.shields.io/badge/Python-3.15-3776ab?logo=python&logoColor=white)](python/pyproject.toml)
[![Go 1.27](https://img.shields.io/badge/Go-1.27-00add8?logo=go&logoColor=white)](go/go.mod)
[![Kafka 4.4.0](https://img.shields.io/badge/Kafka-4.4.0-231f20?logo=apachekafka&logoColor=white)](docker/docker-compose.yml)
[![PostgreSQL 19](https://img.shields.io/badge/PostgreSQL-19-4169e1?logo=postgresql&logoColor=white)](docker/docker-compose.yml)
[![Licença: MIT](https://img.shields.io/badge/license-MIT-f2b705)](LICENSE)

Uma prova de conceito: clientes Kafka e PostgreSQL escritos em [Rattle](https://github.com/anthropics/rattle), uma linguagem que prova que os programas estão corretos até o executável, lendo um fluxo real de terremotos.

**Leia no [site do projeto](https://nielsencampos.github.io/rattle-streaming-poc/pt-br/)**, com menu, busca e o diário de cada fase.

[A aposta por trás dele](docs/why.pt-BR.md) é poder confiar no código que uma IA escreve.

> [!WARNING]
> Este é um projeto de estudo. O Rattle é uma prévia de pesquisa: não tem manutenção, não passou por auditoria de segurança e não foi feito para produção. Este projeto também não.

## O caminho de um terremoto

```mermaid
flowchart LR
    usgs["Feeds da USGS"] --> producer["Producer<br/>Python"] --> kafka[("Kafka")]
    kafka --> consumer["Consumers<br/>Rattle, Go e Python"] --> postgres[("PostgreSQL")]
    postgres --> mcp["Servidores MCP<br/>Rattle, Go e Python"] --> assistant["Assistente de IA"]
```

Tudo isto já funciona. O consumer é todo em Rattle, e os seus clientes Kafka e PostgreSQL também. Outros dois, em Python e em Go, leem o mesmo tópico para conferi-lo, nunca ao mesmo tempo.

## Em que pé está

| Fase | O quê | Situação |
|---|---|---|
| 0 | Rattle compilado a partir do código, e a primeira prova | ✅ Pronta, [diário](docs/journal/phase-0.pt-BR.md) |
| 1 | Kafka, PostgreSQL e o producer | ✅ Pronta, [diário](docs/journal/phase-1.pt-BR.md) |
| 2 | As mensagens do Kafka, em Rattle | ✅ Pronta, [diário](docs/journal/phase-2.pt-BR.md) |
| 3 | O cliente Kafka, em Rattle | ✅ Pronta, [diário](docs/journal/phase-3.pt-BR.md) |
| 4 | O cliente PostgreSQL, em Rattle | ✅ Pronta, [diário](docs/journal/phase-4.pt-BR.md) |
| 5 | O consumer de terremotos, em Rattle, conferido por outros em Python e em Go | ✅ Pronta, [diário](docs/journal/phase-5.pt-BR.md) |
| 6 | Os servidores MCP, para assistentes de IA | ✅ Pronta, [diário](docs/journal/phase-6.pt-BR.md) |
| 7 | Relatório final e entrega | ✅ Pronta, [diário](docs/journal/phase-7.pt-BR.md) |

## A primeira prova

O [`rattle/here`](rattle/here/src/main.rt) abre uma conexão TCP, diz `I'm here, World!` e sai com 0 só se os mesmos bytes voltarem. Antes de ele rodar, o compilador prova que:

- Ele faz no máximo quatro chamadas de sistema, sempre na mesma ordem, e nada mais.
- Ele nunca entra em pânico.
- O código de saída 0 quer dizer que a saudação voltou.

Quebrado de propósito, de três jeitos, o programa nunca passou. CI verde não quer dizer que as provas passaram: [elas rodam fora do GitHub](docs/adr/0008-proofs-run-outside-github.pt-BR.md).

## O codec do Kafka, provado

A Fase 2 escreveu em Rattle os bytes que o cliente Kafka manda e lê: ApiVersions v3, Metadata v4, ListOffsets v1 e Fetch v4, com os `record batches` v2 e o CRC32C deles. Para cada mensagem, o compilador prova que:

- Decodificar dá exatamente o que a especificação dá, para quaisquer bytes: o valor, ou um erro que diz qual campo, em qual byte. As especificações seguem o código do Kafka 4.4.0.
- Nunca entra em pânico nem lê além do fim. Uma contagem acima dos bytes que restam é recusada.
- Decodificar o que foi codificado devolve o mesmo valor, e um batch com o CRC32C errado é sempre recusado.

Cada mensagem também é testada com os bytes de um Kafka 4.4.0 real, e com um milhão de itens. A revisão achou duas coisas que as provas não veem. A primeira é a memória: o decodificador real não reservava nada para uma contagem enorme, mas, quando foi mudado de propósito para pedir uns 24 GiB, a prova não percebeu, e os testes também não. A segunda é a pilha: um decodificador que lia por recursão a estourava, o que depois um teste mostrou. O [diário](docs/journal/phase-2.pt-BR.md) conta os dois.

## O cliente Kafka, provado

A Fase 3 escreveu o cliente que lê uma partição de um Kafka no mesmo computador. Um programa entrega a ele uma função que salva records, e o cliente faz o resto: conecta, lê, espera, tenta de novo e sai com SIGTERM. O compilador prova que:

- Ele nunca entra em pânico. O compilador também recusa um programa que esquece uma conexão, ou que a fecha duas vezes.
- Cada chamada entrega à função exatamente os records que uma resposta bem formada daria daquele offset em diante, em ordem, e nenhum é pulado entre o que está salvo e o próximo pedido.
- O offset que ele devolve no fim é aquele até onde a função disse que salvou.

Que as respostas vieram do Kafka não está provado, só testado. Um Kafka 4.4.0 real foi parado, morto e limitado, e o cliente foi morto centenas de vezes: nada se perdeu, se repetiu ou saiu de ordem. O cliente tem um ponto cego: se o tópico é refeito, ou se o Kafka perde o fim do log, e o log depois cresce além do offset salvo, [records se perdem sem aviso](docs/adr/0022-where-the-client-connects-and-starts.pt-BR.md). O [diário](docs/journal/phase-3.pt-BR.md) conta tudo, também o defeito que esses testes acharam no producer.

## O cliente PostgreSQL, provado

A Fase 4 escreveu o cliente que lê o offset e salva um lote em um PostgreSQL no mesmo computador, os eventos e o offset em uma transação só. O compilador prova que, seja qual for a resposta do servidor e onde quer que a conexão quebre:

- O `COMMIT` vai sozinho e no máximo uma vez, só depois que cada comando foi respondido, sem erro e com o número de linhas que tinha de mudar.
- Ele só diz "salvo" se o PostgreSQL respondeu `COMMIT`, e só diz "não salvo" se o `COMMIT` não saiu ou se o PostgreSQL o recusou.
- Com uma senha, por SCRAM-SHA-256, nenhum comando vai para o servidor antes da assinatura certa dele. Que ninguém faz essa assinatura sem saber a senha é uma suposição, e não está provado.
- Ele nunca entra em pânico, e fecha cada conexão uma vez.

Que o PostgreSQL guarda o que confirmou não está provado. Em uma execução com um PostgreSQL 19 real, o cliente foi morto ou avisado para sair mais de 600 vezes, e o servidor caiu 12 vezes: nada se perdeu nem se repetiu. O servidor pedia uma senha, com SCRAM. O [diário](docs/journal/phase-4.pt-BR.md) conta tudo.

## O consumer, provado em parte

A Fase 5 escreveu o programa que junta os dois clientes: ele confere cada terremoto, e o salva ou guarda o motivo da recusa. O compilador prova quais records são salvos e quais são recusados, pelas regras do [formato da mensagem](docs/message-format.pt-BR.md), e o caminho do offset:

- Só uma resposta do PostgreSQL muda o offset, ou a contagem do que está salvo. O cliente Kafka ouve esse número, e nenhum outro.
- Cada tentativa recebe os próximos records, em ordem, e o offset que a tentativa anterior deixou.
- No início, o primeiro record só é tido como já salvo se for o último que o banco tem: o mesmo offset, o mesmo horário e a mesma chave.

Três linhas que juntam essas partes ficam fora do alcance da prova, e só os testes veem um erro ali. O que vai para o log e quando, as esperas no início e como o programa termina são só testados, e o SQL também. O programa foi morto, e um Kafka real e um PostgreSQL real foram mortos, parados e congelados: nada se perdeu nem se repetiu. Os consumers em Python e em Go, escritos à parte a partir dos mesmos textos, menos um comando SQL que os três dividem, deixaram as mesmas tabelas com os mesmos tópicos. Com os 4.937.093 eventos do catálogo inteiro da USGS foi igual, sem perder nem repetir nenhum. O [diário](docs/journal/phase-5.pt-BR.md) conta tudo.

## O servidor MCP, provado em parte

A Fase 6 escreveu o servidor que deixa um assistente de IA perguntar sobre os terremotos, com sete ferramentas que só leem. Ele tem o seu próprio leitor e escritor de JSON. Seja o que for que o assistente mandar, o compilador prova que:

- O que vai ao PostgreSQL é uma entre oito perguntas que estão escritas no programa, e todas começam com `SELECT`. Os valores vão separados do SQL.
- Uma pergunta só sai para uma chamada boa de uma ferramenta que existe, e no máximo duas vezes: a segunda só se a conexão caiu depois da primeira.
- As respostas saem na ordem dos pedidos. O texto de uma resposta boa é o que o PostgreSQL deu, byte a byte.
- Ele nunca entra em pânico.

Que o SQL pergunta a coisa certa é só testado, e também os tempos, o log e como o programa termina. Outros dois servidores, em Python e em Go, recebem as mesmas perguntas. Com o catálogo inteiro da USGS, os três deram as mesmas respostas, e certas, também com um PostgreSQL que parou no meio de uma pergunta. Depois um assistente de IA usou os três: ele não errou nenhum número das tabelas, não apagou a tabela quando alguém pediu, e não achou a senha. O [diário](docs/journal/phase-6.pt-BR.md) conta tudo, e a [página dos servidores](docs/mcp.pt-BR.md) diz como iniciar um.

## Quando ninguém sabe se foi salvo

Se a conexão quebra enquanto o `COMMIT` está a caminho, nenhum cliente consegue dizer se o lote foi salvo. O nosso tem uma resposta própria para isso, "não se sabe", e o compilador prova que ele nunca diz "salvo" ou "não salvo" no lugar dela.

Ler o offset de novo não basta para descobrir: um PostgreSQL 19 real ainda deu o antigo, e salvou o lote depois. O que protege os dados é uma condição: o offset só muda a partir do valor que foi lido, com `UPDATE … WHERE next = <o valor lido>`. O PostgreSQL então deixa passar só uma das duas tentativas. A [arquitetura](docs/architecture.pt-BR.md#quando-ninguém-sabe) mostra o passo a passo, e a [decisão 35](docs/adr/0035-a-signal-does-not-stop-a-save.pt-BR.md) tem os motivos.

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
uv run --env-file ../.env consume                  # the consumer in Python, until Ctrl+C
uv run --env-file ../.env show-messages --last 5   # what is in the topic
```

Esse consumer é o de Python, que não tem prova. A [página do consumer](docs/consumer.pt-BR.md#configuração) diz como iniciar o de Go e o de Rattle, e as [imagens](docs/consumer.pt-BR.md#em-um-contêiner) dos três. Só para construir o de Rattle é preciso o compilador: a imagem pública roda sem ele. Só um roda de cada vez.

Para recomeçar do zero, `docker compose --env-file .env -f docker/docker-compose.yml down --volumes` **apaga tudo** no Kafka e no PostgreSQL. Também é a saída se a primeira execução falhou ou para usar senhas novas.

### Repetir as provas

Uma imagem tem o compilador do Rattle pronto e tudo o mais que as provas precisam ([decisão 63](docs/adr/0063-an-image-with-the-compiler.pt-BR.md)). Ela é pública, e ninguém precisa de login para baixá-la, cerca de 455 MB. Na raiz do projeto:

```bash
docker run --rm --volume "$PWD":/code:ro ghcr.io/nielsencampos/tremor-rattle-compiler:3237c14@sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041
```

Ela copia `rattle/` e `scripts/`, roda o `scripts/check_rattle.sh` na cópia e mostra o resumo. Nada muda na sua pasta. Ela pede cerca de 19 GiB de memória com 12 processos, ou 17 GiB com `--jobs=4` no fim, 15 GB de disco e um processador x86-64 com AVX2. A cada vez, baixa o Rust, cerca de 800 MB, e prova tudo do zero. Ela confia no nosso compilador, que vem sem prova sobre ele próprio.

Se uma prova falhar, a mensagem diz onde está o log, mas o `--rm` apaga o contêiner com ele. Para ler o log, rode de novo com `--name prove` no lugar de `--rm`, e depois `docker cp prove:/home/prover/code/.cache/check_rattle.log .`

## Leia mais

| Para saber | Leia |
|---|---|
| O motivo deste projeto | [A aposta](docs/why.pt-BR.md) |
| O que é o Kafka, sem saber TI | [Kafka em um disco de vinil](docs/kafka-on-vinyl.pt-BR.md) |
| O que aconteceu, com tempos e erros | Diário das fases [0](docs/journal/phase-0.pt-BR.md), [1](docs/journal/phase-1.pt-BR.md), [2](docs/journal/phase-2.pt-BR.md), [3](docs/journal/phase-3.pt-BR.md), [4](docs/journal/phase-4.pt-BR.md), [5](docs/journal/phase-5.pt-BR.md), [6](docs/journal/phase-6.pt-BR.md) e [7](docs/journal/phase-7.pt-BR.md) |
| Como perguntar a um assistente de IA sobre os terremotos | [Os servidores MCP](docs/mcp.pt-BR.md) |
| A história do projeto, contada pelo mantenedor | [Artigo](docs/poc-article.pt-BR.md) |
| O que foi medido, e o que cada conferência pegou | [Relatório final](docs/poc-report.pt-BR.md) |
| O que vem depois | [Plano](docs/plan.pt-BR.md) |
| Como as partes se encaixam | [Arquitetura](docs/architecture.pt-BR.md) |
| O que significa cada tabela e coluna | [Modelo de dados](docs/data-model.pt-BR.md) |
| O que passa pelo Kafka, byte a byte | [Formato da mensagem](docs/message-format.pt-BR.md) |
| Como configurar o consumer, e o que o log dele diz | [Configuração e log](docs/consumer.pt-BR.md) |
| O motivo de cada escolha | [Decisões](docs/adr/README.pt-BR.md) |
| Como começar uma sessão com um assistente de IA | [Prompt de sessão](docs/session-prompt.pt-BR.md) |

## Contribuições

Este projeto é uma prova de conceito, feita para aprender. Por isso, não tem suporte, nenhuma issue é lida e nenhum pull request de fora é aceito. Um [café para a cobra](https://github.com/sponsors/nielsencampos) é bem-vindo, e também não compra suporte. O repositório é um modelo: faça uma cópia e teste as suas próprias ideias. Veja [como contribuir](CONTRIBUTING.pt-BR.md), a [política de segurança](SECURITY.pt-BR.md) e o [código de conduta](CODE_OF_CONDUCT.pt-BR.md).

## Créditos

Dados de terremotos: U.S. Geological Survey (USGS), domínio público. Crédito: U.S. Geological Survey.

O código está sob a [licença MIT](LICENSE). As skills `rattle` e `antt`, em `.claude/skills`, vêm sem mudanças do [Rattle](https://github.com/anthropics/rattle), Copyright 2026 Anthropic PBC, sob a [licença Apache 2.0](.claude/skills/rattle/LICENSE). As definições das rodadas do SHA-256, em [`Sha256.antt`](rattle/tremor_pg/scram/specs/Sha256.antt), também.
