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
- [Fase 2](../docs/journal/phase-2.pt-BR.md): as mensagens do Kafka, provadas em Rattle e testadas com um broker real, e os dois pontos cegos das provas que a revisão achou.
- [Fase 3](../docs/journal/phase-3.pt-BR.md): o cliente Kafka, provado em Rattle e testado com um Kafka real que para, morre e volta, o que a revisão conseguiu fazer a prova aceitar, e o defeito que os testes acharam no nosso producer.
- [Fase 4](../docs/journal/phase-4.pt-BR.md): o cliente PostgreSQL, provado em Rattle, a entrada com senha, só em um servidor que assina, as mortes no meio de lotes com um PostgreSQL real, e o que fazer quando ninguém sabe se um lote foi salvo.
- [Fase 5](../docs/journal/phase-5.pt-BR.md): o consumer de terremotos, em Rattle, com o caminho do offset provado, e outros dois, em Python e em Go, para conferi-lo. Os três leram os 4.937.093 eventos do catálogo inteiro da USGS e deixaram as mesmas tabelas, sem perder nem repetir nenhum. As [imagens](../docs/consumer.pt-BR.md#em-um-contêiner) deles são públicas.
- [Fase 6](../docs/journal/phase-6.pt-BR.md): os servidores MCP, em Rattle, Go e Python. Os três dão as mesmas respostas, e certas, com o catálogo inteiro da USGS, e um assistente de IA os usou. As [imagens](../docs/mcp.pt-BR.md#iniciar-em-um-contêiner) deles são públicas.
- [Fase 7](../docs/journal/phase-7.pt-BR.md), em andamento: o site, anotações para o relatório, e nove execuções com o catálogo inteiro. Os três consumers deixaram as mesmas tabelas, e o Rattle foi o mais lento e o mais leve na memória. O [relatório final](../docs/poc-report.pt-BR.md) tem tudo.

## O que é

A USGS publica os terremotos do mundo todo. Um producer, em Python, lê esses dados e os envia ao Kafka. Um consumer confere cada um e o guarda no PostgreSQL. Esse consumer e os seus clientes Kafka e PostgreSQL são escritos em [Rattle](https://github.com/anthropics/rattle), uma linguagem que prova que os programas estão corretos até o executável.

## Em que ponto está

As Fases 0 a 6 estão prontas, e o [plano](../docs/plan.pt-BR.md) descreve todas. A Fase 7, a última, está em andamento: as medições e o relatório estão prontos, e falta um artigo.

| Fase | O que traz | Situação |
|---|---|---|
| 0 | O Rattle compilado e o primeiro programa provado | Pronta |
| 1 | O Kafka, o PostgreSQL, a mensagem e o producer | Pronta |
| 2 | As mensagens do Kafka, em Rattle | Pronta |
| 3 | Cliente Kafka, em Rattle | Pronta |
| 4 | Cliente PostgreSQL, em Rattle | Pronta |
| 5 | Consumer de terremotos, em Rattle, conferido por outros em Python e em Go | Pronta |
| 6 | Servidores MCP, para perguntar sobre os terremotos, em Rattle, Go e Python | Pronta |
| 7 | Medidas, relatório, artigo e revisão final | Em andamento |

## O que foi provado e o que não foi

**Provado:** um programa pequeno, [`rattle/here`](../rattle/here/src/main.rt), que abre uma conexão TCP, envia uma saudação e lê a resposta.

- Ele faz no máximo quatro chamadas de sistema, em ordem, e nada mais. Nunca entra em pânico.
- Se o código de saída é 0, a resposta foi a mesma saudação.

**Provado:** as mensagens do Kafka que o cliente usa, em [`rattle/tremor_kafka`](../rattle/tremor_kafka): ApiVersions v3, Metadata v4, ListOffsets v1 e Fetch v4, com os `record batches` v2 e o CRC32C deles.

- Decodificar dá exatamente o que a especificação dá, para quaisquer bytes, com um erro que diz qual campo, em qual byte. Nunca entra em pânico nem lê além do fim.
- Uma contagem acima dos bytes que restam é recusada, e um batch com o CRC32C errado sempre é.
- Decodificar o que foi codificado devolve o mesmo valor.

**Provado:** o cliente Kafka, em [`rattle/tremor_kafka/client`](../rattle/tremor_kafka/client), que lê uma partição e entrega os records a uma função que os salva.

- Cada chamada tem exatamente os records que uma resposta bem formada daria daquele offset em diante, em ordem. Nenhum é pulado entre o que está salvo e o próximo pedido.
- O offset que ele devolve é aquele até onde a função disse que salvou. Ele nunca entra em pânico.

**Provado:** o cliente PostgreSQL, em [`rattle/tremor_pg`](../rattle/tremor_pg), que salva um lote e o seu offset em uma transação só, seja qual for a resposta do servidor e onde quer que a conexão quebre.

- O `COMMIT` vai sozinho e no máximo uma vez, só depois que cada comando foi respondido, sem erro e com o número de linhas que tinha de mudar.
- Ele só diz "salvo" se o PostgreSQL respondeu `COMMIT`. Se ninguém tem como saber, ele diz isso, e nunca "salvo" ou "não salvo". Nunca entra em pânico.
- Com uma senha, nenhum comando vai para o servidor antes da assinatura certa dele. Que ninguém faz essa assinatura sem saber a senha é uma suposição, e não está provado.

**Provado:** o caminho do offset no consumer, em [`rattle/consumer`](../rattle/consumer).

- Só uma resposta do PostgreSQL muda o offset, ou a contagem do que está salvo, e o cliente Kafka ouve esse número, e nenhum outro.
- Cada tentativa recebe os próximos records, em ordem, e o offset que a tentativa anterior deixou.

**Provado:** o que o servidor MCP pergunta, em [`rattle/mcp`](../rattle/mcp), seja o que for que o assistente mandar. Ele tem o seu próprio leitor e escritor de JSON, em [`rattle/json`](../rattle/json).

- O que vai ao PostgreSQL é uma entre oito perguntas escritas no programa, todas começando com `SELECT`, e só para uma chamada boa de uma ferramenta que existe. Os valores vão separados do SQL.
- As respostas saem na ordem dos pedidos, e o texto de uma resposta boa é o que o PostgreSQL deu, byte a byte. Nunca entra em pânico.

**Testado, mas não provado:**

- Que essas respostas são as que o Kafka mandou. Um Kafka real foi parado, morto e limitado, e o cliente foi morto 689 vezes em uma execução: nada se perdeu, se repetiu ou saiu de ordem.
- Que o PostgreSQL guarda o que confirmou e desfaz uma transação cuja conexão fechou antes do `COMMIT`. Em uma execução com um PostgreSQL real, o cliente foi morto ou avisado para sair mais de 600 vezes, e o servidor caiu 12 vezes: nada se perdeu nem se repetiu.
- O resto do consumer: o SQL, o log, as esperas, e o que acontece quando ele é morto, ou quando os servidores dele são mortos, parados ou congelados. Outros dois consumers, em Python e em Go, deixam as mesmas tabelas, também com o catálogo inteiro da USGS.
- O resto do servidor MCP: que o SQL pergunta a coisa certa, os tempos, o log e como ele termina. Outros dois, em Python e em Go, dão as mesmas respostas.
- O producer, que é em Python. A primeira execução real dele publicou 1.812 terremotos no Kafka.
- Que um decodificador mantém a mesma pilha e não reserva memória antes das suas conferências, com quantos itens forem. Testes com um milhão de itens mostram isso, e o código usa laços, sem recursão.
- O que os valores do Kafka querem dizer, como um offset −1 com erro. As especificações dizem quais bytes vêm, não o que o Kafka quer dizer com eles.

**Não provado:**

- O que o cliente Kafka não consegue ver: se o tópico é refeito, ou se o Kafka perde o fim do log, e o log depois cresce além do offset salvo, [records se perdem sem aviso](../docs/adr/0022-where-the-client-connects-and-starts.pt-BR.md).
- O compilador. O que foi compilado aqui vem sem prova sobre ele mesmo, e nós confiamos nele.
- O mundo lá fora: a rede, o Kafka e o PostgreSQL. Uma prova cobre o que o nosso código faz com o que eles respondem.

CI verde não quer dizer que as provas passaram: [elas rodam fora do GitHub](../docs/adr/0008-proofs-run-outside-github.pt-BR.md).

## Créditos

Dados de terremotos: U.S. Geological Survey (USGS), domínio público. Crédito: U.S. Geological Survey.

O código está no [GitHub](https://github.com/nielsencampos/rattle-streaming-poc), sob a [licença MIT](../LICENSE), e o [README](../README.pt-BR.md) diz como rodar.
