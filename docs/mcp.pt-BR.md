# Os servidores MCP: tools, respostas e erros

[English](mcp.md) · **Português (Brasil)** · [Español (Latinoamérica)](mcp.es-419.md)

Um assistente de IA faz perguntas sobre os terremotos, e um servidor responde com o que está no PostgreSQL, sem nunca mudar nada. São três servidores, em [Rattle](#iniciar-o-de-rattle), [Python](#iniciar-o-de-python) e [Go](#iniciar-o-de-go), e esta página é o contrato entre eles.

Os exemplos estão em `testdata/mcp-v1/`:

| Arquivo | O que tem |
|---|---|
| `tools.json` | O que cada servidor anuncia: as instruções, e cada tool com a sua descrição e o seu schema |
| `queries/` | O SQL de cada tool. Nenhuma outra pergunta vai para o PostgreSQL. Cada um começa com `SELECT`, com o seu `WITH` dentro ([decisão 64](adr/0064-postgresql-writes-the-answer.pt-BR.md)) |
| `rows.sql` | Linhas inventadas, para os exemplos |
| `cases.json` | Perguntas sobre essas linhas, cada uma com os seus valores e a sua resposta, ou o seu erro |

## As tools

São sete, todas só de leitura.

| Tool | O que responde |
|---|---|
| `data_freshness` | Que horas são no banco, e quão recentes são os dados |
| `earthquake_counts` | Quantos terremotos houve, por dia ou por magnitude |
| `earthquake_revisions` | As versões de um evento, da mais nova para a mais antiga |
| `get_earthquake` | Um evento, pelo ID |
| `largest_earthquakes` | Os maiores terremotos dos últimos dias |
| `list_rejected_events` | O que o consumer recusou, com o motivo |
| `search_earthquakes` | Os eventos de um período, de uma região e de uma faixa de magnitude, do mais recente para o mais antigo |

- **Só `earthquake`** conta em `largest_earthquakes` e `earthquake_counts`. O `search_earthquakes` traz todos os tipos, também explosões, e diz qual é o de cada evento.
- **Um evento cujo ID foi trocado** só aparece em `get_earthquake` e `earthquake_revisions`, pelo ID antigo. O `superseded_by` dele tem o novo.
- **A ordem nunca depende da sorte.** Com a mesma data ou a mesma magnitude, quem decide é o ID, byte a byte.

## O que cada tool recebe

Um `null` conta como um valor ausente. Os nomes são exatos, também nas letras maiúsculas e minúsculas. Se um nome vem duas vezes, vale o último.

| Argumento | Em qual tool | Se falta | O que pode ser |
|---|---|---|---|
| `start` | `earthquake_counts`, `search_earthquakes` | Sem limite | Uma data. Esse momento está incluído |
| `end` | `earthquake_counts`, `search_earthquakes` | Sem limite | Uma data. Esse momento não está incluído |
| `min_latitude`, `max_latitude` | `search_earthquakes` | Sem limite | De -90 a 90 graus, com no máximo 6 casas decimais |
| `min_longitude`, `max_longitude` | `search_earthquakes` | Sem limite | De -180 a 180 graus, com no máximo 6 casas decimais |
| `min_magnitude`, `max_magnitude` | `search_earthquakes` | Sem limite | De -3 a 10, com no máximo 2 casas decimais |
| `days` | `largest_earthquakes` | 7 | De 1 a 150.000, cada um de 24 horas, de agora para trás |
| `event_id` | `get_earthquake`, `earthquake_revisions` | Um erro | De 1 a 255 bytes, sem o caractere zero |
| `by` | `earthquake_counts` | Um erro | `day` ou `magnitude` |
| `limit` | As tools que dão uma lista, menos `earthquake_counts` | 20 | De 1 a 100 |

- **Uma data** é um dia, `2026-12-28`, ou seja, o seu primeiro momento, ou um momento, `2026-12-28T15:04:05Z`. É sempre em UTC. O dia tem de existir, e os anos vão de 0001 a 9999.
- **Latitude, longitude e magnitude** são textos, como `"-23.5"`, sem sinal de mais, sem expoente e sem zero na frente ([decisão 65](adr/0065-each-server-checks-the-values.pt-BR.md)).
- **`days` e `limit`** são números do JSON escritos só com algarismos: `20.0` e `2e1` são recusados.
- **Por dia,** `start` e `end` são obrigatórios, com no máximo 366 dias entre eles. Por magnitude, qualquer período serve.
- **A caixa não atravessa os 180 graus de longitude.** Para isso, busque duas vezes.

## As respostas

Cada resposta tem um texto, com um objeto JSON em uma linha. Quem o escreve é o PostgreSQL, então os três servidores dão os mesmos bytes ([decisão 64](adr/0064-postgresql-writes-the-answer.pt-BR.md)).

| Tool | O que o objeto tem |
|---|---|
| `search_earthquakes`, `largest_earthquakes` | `earthquakes`, uma lista, e `more` |
| `get_earthquake` | O próprio evento, com `superseded_by` |
| `earthquake_revisions` | `revisions`, uma lista, e `more`. Cada uma tem `updated_at`, `magnitude`, `status`, `published_at` e `ingested_at` |
| `earthquake_counts` por dia | `counts`, com `day` e `count` em cada item, e `total` |
| `earthquake_counts` por magnitude | `counts`, com `magnitude_from`, `magnitude_below` e `count` em cada item, e `total` |
| `list_rejected_events` | `rejected_events`, uma lista, e `more`. Cada um tem `topic`, `partition`, `offset`, `reason`, `payload_bytes` e `rejected_at` |
| `data_freshness` | `now`, `last_occurred_at`, `last_updated_at` e `last_ingested_at`. Os três últimos são `null` se as tabelas estão vazias |

- **`more`** diz se havia outros além do limite.
- **As datas** são em UTC, com milissegundos, como `2026-12-28T15:04:05.000Z`. O que é menor que um milissegundo é cortado.
- **Magnitude, profundidade, latitude e longitude** são textos com todos os algarismos, como `"7.40"`. O [modelo de dados](data-model.pt-BR.md) explica as colunas.
- **Um dia ou uma faixa de magnitude sem terremoto** não está na lista das contagens.
- **O conteúdo de um registro recusado nunca sai,** só o seu tamanho. Ele vem de fora, e poderia tentar dar ordens ao assistente.
- **O lugar e os outros textos de um evento** também vêm de fora, da USGS. As instruções do servidor dizem que eles são dados, e nunca ordens. Isso é um pedido ao assistente, e não uma garantia.
- **Uma resposta de mais de 1 MiB** não sai. No lugar dela vai um [erro](#quando-o-postgresql-falha).

## Quando um valor está errado

A resposta é um erro da tool, com uma destas frases, e nada vai para o PostgreSQL. Nenhuma frase repete o que chegou.

| Frase | Quando |
|---|---|
| `unknown argument: TOOL takes only NAMES` | Um nome que a tool não tem. `NAMES` é a lista dos que ela tem. Para `data_freshness`, o fim é `takes none` |
| `start must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | `start` não é uma data |
| `end must be a time in UTC, such as 2026-12-28 or 2026-12-28T15:04:05Z` | O mesmo, para `end` |
| `min_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | Não segue a regra |
| `max_latitude must be a text with a number from -90 to 90, with at most 6 decimal places, such as "-23.5"` | O mesmo |
| `min_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | O mesmo |
| `max_longitude must be a text with a number from -180 to 180, with at most 6 decimal places, such as "-122.5"` | O mesmo |
| `min_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | O mesmo |
| `max_magnitude must be a text with a number from -3 to 10, with at most 2 decimal places, such as "4.5"` | O mesmo |
| `days must be a whole number from 1 to 150000` | O mesmo |
| `event_id is missing` | Não veio, ou é `null` |
| `event_id must be a text from 1 to 255 bytes, with no character zero` | Não segue a regra |
| `by is missing` | Não veio, ou é `null` |
| `by must be day or magnitude` | É outra coisa |
| `limit must be a whole number from 1 to 100` | Não segue a regra |
| `start and end are needed to count by day` | Falta um deles |
| `start must be before end` | São iguais, ou estão invertidos |
| `start and end must have at most 366 days between them to count by day` | O período é maior |
| `min_latitude must not be above max_latitude` | Estão invertidos |
| `min_longitude must not be above max_longitude: for a box that crosses 180 degrees, search twice` | O mesmo |
| `min_magnitude must not be above max_magnitude` | O mesmo |

**Só o primeiro problema dá a frase.** Primeiro vem um nome que a tool não tem. Depois, cada valor, na ordem do `tools.json`. Por fim, os valores que não combinam entre si, na ordem da tabela acima.

**Um evento que não existe** também dá um erro, `there is no event with this event_id`, em `get_earthquake` e `earthquake_revisions`. Aqui o PostgreSQL foi consultado. Uma busca que não encontra nada não é um erro: a lista vem vazia.

## Quando o PostgreSQL falha

Também é um erro da tool. O assistente só recebe uma destas frases, e o detalhe vai para o log ([decisão 66](adr/0066-a-question-is-repeated-once.pt-BR.md)).

| Frase | Quando |
|---|---|
| `the database did not answer: try again in a moment` | Ele não está lá, está iniciando ou parando, não tem lugar para mais uma conexão, o tempo acabou, ou deu outro erro que passa sozinho ([decisão 30](adr/0030-which-errors-of-postgresql-pass.pt-BR.md)), como um disco cheio |
| `the question took more than 5 seconds: ask for less, such as a shorter period` | O PostgreSQL parou a pergunta, no limite dele para este usuário |
| `the answer is too large: ask for fewer with limit` | Tem mais de 1 MiB |
| `the database gave an error: the log of the server says which one` | Qualquer outro, como uma senha errada ou uma tabela que falta |

- **O servidor se conecta na primeira pergunta,** e guarda a conexão para as próximas. Ele inicia, e diz quais tools tem, mesmo sem o PostgreSQL.
- **Se a conexão cai,** o servidor abre outra e repete a pergunta uma vez. Ler duas vezes não muda nada.
- **Ele espera** até 5 segundos por uma conexão, e até 10 por uma resposta.
- **Até 5 servidores** podem estar conectados ao mesmo tempo, que é o limite do `tremor_mcp`. Cada assistente aberto inicia um.

## O protocolo

O assistente inicia o servidor como um programa, e os dois conversam pela entrada e pela saída padrão dele, com um objeto JSON em cada linha, em UTF-8. Os três servidores respondem a duas versões do MCP: `2026-07-28`, em que cada pedido diz a sua versão, e `2025-11-25`, que começa com `initialize`.

| Pedido | Versão | Resposta |
|---|---|---|
| `server/discover` | 2026-07-28 | As versões, as instruções e o que o servidor tem |
| `initialize` | 2025-11-25 | O mesmo, para essa versão |
| `ping` | 2025-11-25 | Um resultado vazio |
| `tools/list` | As duas | Todas as tools, em uma página |
| `tools/call` | As duas | Um texto, e `isError` se for um erro da tool |

O que está errado no próprio pedido, e não em um valor, é um erro do protocolo:

| Código | Quando |
|---|---|
| `-32601` | Um método que o servidor não tem |
| `-32602` | Uma tool que não existe, `arguments` que não é um objeto, ou um pedido de `2026-07-28` sem `io.modelcontextprotocol/clientCapabilities` no `_meta` |
| `-32022` | Uma versão do protocolo que o servidor não fala, na forma de `2026-07-28` |

**As respostas podem vir em outra ordem.** O `id` diz de qual pedido é cada uma.

**Quando ninguém lê as respostas** depois do fim da entrada, o servidor sai com o código 0. O de Go faz isso 5 segundos depois do fim. Os de Rattle e Python fazem isso depois de 5 segundos seguidos sem lugar para o próximo pedaço. Assim, um servidor esquecido não segura uma das 5 conexões. Se a saída for um terminal, e não um pipe ou um socket como em um assistente, os de Rattle e Python podem nunca sair, e o de Rattle nem com um `SIGTERM`.

**O que pode ser diferente em cada servidor,** porque vem da biblioteca de cada linguagem, ou do jeito como o servidor é feito:

- O nome do servidor e a sua versão, a ordem das chaves, e os campos sobre cache e sobre o que o servidor anuncia além das tools.
- As palavras de um erro do protocolo. Só o código é igual.
- O que acontece com uma linha que não é JSON ou não é UTF-8, vários pedidos em uma linha, um pedido antes do `initialize`, e uma linha de mais de 64 KiB. Nenhum servidor pode mandar nada ao PostgreSQL por causa deles, nem deixar de responder a pedidos bons por mais do que isso. O de Go pula essas linhas em silêncio, mas dá um erro a um pedido antes do `initialize`.
- O que acontece com metade de um par de escapes `\u`, como `\ud800` sozinho, que não é nenhum caractere. Para os de Rattle e Python, a linha não é JSON: o primeiro não responde, e o segundo dá um erro. O de Go lê outro caractere no lugar, e continua.
- O que acontece quando falta uma tabela. O de Rattle prepara todas as perguntas quando se conecta, então qualquer pergunta dá o erro, também uma que não usa essa tabela. Nos de Python e Go, só as perguntas que a usam.
- O que acontece com os pedidos que chegaram logo antes do fim da entrada. O de Rattle não pergunta nada ao PostgreSQL depois do fim, mas, se a entrada for um arquivo, responde tudo ([decisão 72](adr/0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md)). Ele entrega as respostas prontas a quem ainda as lê. Os de Python e Go podem sair sem entregar algumas, mesmo assim.

## Configuração e log

A configuração são variáveis de ambiente, conferidas nesta ordem. Uma variável vazia conta como ausente.

| Variável | Padrão | O que é |
|---|---|---|
| `POSTGRES_MCP_PASSWORD` | nenhum | A senha do `tremor_mcp`, só com ASCII imprimível |
| `TREMOR_POSTGRES_PORT` | `5432` | A porta do PostgreSQL neste computador, com a [regra dos consumers](consumer.pt-BR.md#configuração) |

O endereço é sempre `127.0.0.1`, e o banco é `tremor`.

A saída padrão pertence ao protocolo, então o log vai para a saída de erro, uma linha para cada coisa, escrita como na [decisão 45](adr/0045-one-line-that-may-be-lost.pt-BR.md). As palavras em maiúsculas mudam.

| Nível | Frase | Quando |
|---|---|---|
| `INFO` | `started: waiting for questions` | A configuração está certa |
| `INFO` | `answered: TOOL, MS ms` | O PostgreSQL respondeu, também que um evento não existe. O tempo inclui a espera por outras perguntas. No de Rattle, que responde uma linha por vez, ele começa quando o servidor pega a linha |
| `WARNING` | `refused: TOOL, SENTENCE` | Um valor errado, ou uma resposta grande demais. A frase é a que o assistente recebeu |
| `WARNING` | `connection lost: asking again` | Antes da única repetição |
| `WARNING` | `LINES log lines lost` | Linhas que não acharam espaço, contadas como nos [consumers](consumer.pt-BR.md#linhas-que-se-perderam) |
| `ERROR` | `failed: TOOL, PostgreSQL CODE: WHY` | Uma pergunta que falhou. `CODE` e `WHY` são como nos [consumers](consumer.pt-BR.md#por-que-parou) |
| `INFO` | `stopped: the input ended` | O assistente o fechou. O código do programa é 0 |
| `INFO` | `stopped: a signal asked for it` | SIGTERM ou SIGINT. O código é 0 |
| `ERROR` | `stopped: WHY` | Uma configuração errada, com a [frase dos consumers](consumer.pt-BR.md#por-que-parou) e o nome da variável. O código é 1 |
| `ERROR` | `broke: KIND at PLACE` | Um erro que ninguém esperava, como nos [consumers](consumer.pt-BR.md#por-que-parou). Em uma pergunta, o assistente recebe o código `-32603`, e o servidor continua |

O de Rattle nunca manda `-32603` nem escreve `broke`: está provado que ele não entra em pânico. Ele sai com o código 1, e sem nenhuma linha, se a entrada, a saída ou a saída de erro estiver fechada quando ele inicia, ou se o Linux recusar o que ele precisa para ouvir os sinais e o fim da entrada ([decisão 72](adr/0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md)).

Nenhuma linha tem a senha, um valor que o assistente mandou ou uma resposta.

## Iniciar o de Python

Quem o inicia é o assistente, então ele precisa do comando. Muitos assistentes o leem de um arquivo como este, com a pasta do projeto no lugar de `PROJECT`:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "uv",
      "args": ["run", "--directory", "PROJECT/python", "--env-file", "../.env", "mcp-server"]
    }
  }
}
```

O PostgreSQL precisa estar rodando, com as [tabelas](../README.pt-BR.md#como-rodar). A senha vem do `.env`, e nunca vai neste arquivo. Ele leva menos de um segundo para iniciar.

## Iniciar o de Go

Ele é construído uma vez, em `go/`:

```bash
go build -o ../.cache/mcp-server-go ./cmd/mcp-server
```

O programa só lê variáveis de ambiente, então o `sh` dá a ele as do `.env`:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "sh",
      "args": ["-c", "set -a; . 'PROJECT/.env'; exec 'PROJECT/.cache/mcp-server-go'"]
    }
  }
}
```

O PostgreSQL precisa estar rodando aqui também.

## Iniciar o de Rattle

Ele é construído em `rattle/`, na máquina que tem o compilador. As outras máquinas usam a [imagem](#iniciar-em-um-contêiner) dele. Para construir:

```bash
bazel build //mcp/program:mcp_server
cp -f bazel-bin/mcp/program/mcp_server ../.cache/mcp-server-rattle
```

O assistente o inicia como o de Go:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "sh",
      "args": ["-c", "set -a; . 'PROJECT/.env'; exec 'PROJECT/.cache/mcp-server-rattle'"]
    }
  }
}
```

O PostgreSQL precisa estar rodando aqui também.

## Iniciar em um contêiner

Os três também têm uma imagem: `mcp-go`, `mcp-python` e `mcp-rattle`. Ela é construída uma vez, na raiz do projeto. Para o de Python, só o nome muda:

```bash
docker compose --env-file .env -f docker/docker-compose.yml build mcp-go
```

A do servidor em Rattle tem um comando próprio, na máquina que tem o compilador, como a [do consumer](consumer.pt-BR.md#em-um-contêiner). Quem não o tem baixa a pública, e dá a ela o nome que o Compose procura:

```bash
docker pull ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-mcp-rattle:phase6-pre-rehearsal tremor-mcp-rattle:phase-6
```

O Compose pega a senha no `.env`, e o assistente inicia um contêiner novo de cada vez:

```json
{
  "mcpServers": {
    "earthquakes": {
      "command": "docker",
      "args": [
        "compose", "--progress=quiet", "--env-file", "PROJECT/.env",
        "-f", "PROJECT/docker/docker-compose.yml", "run", "--rm", "--no-TTY", "mcp-go"
      ]
    }
  }
}
```

O contêiner some quando o assistente fecha o servidor, e também se os dois forem mortos. O Compose verifica as configurações antes do servidor, então uma senha vazia ou uma porta errada dá as frases dele, e não as da [tabela](#configuração-e-log). Depois de um `SIGTERM`, o Compose sai com o código 130, e o fim do log pode não aparecer.
