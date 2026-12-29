# O consumer: configuração e log

[English](consumer.md) · **Português (Brasil)** · [Español (Latinoamérica)](consumer.es-419.md)

Os três consumers, em Rattle, Python e Go, leem a mesma configuração e escrevem as mesmas frases no log. Esta página é o contrato entre eles.

## Configuração

São variáveis de ambiente. Elas estão no `.env.example`. Uma variável vazia conta como ausente. Elas são conferidas na ordem da tabela, e a primeira errada para o consumer, com uma [destas frases](#por-que-parou). O `testdata/settings-v1.json` tem valores bons e errados de cada uma, e os testes dos consumers passam por todos.

O producer e o `show-messages` também usam o tópico e a porta do Kafka, e conferem os dois com as mesmas regras, ordem e frases, antes de ler um feed ou de conectar. Com um deles errado, o `produce` sai com código 0, como os consumers ([decisão 44](adr/0044-when-docker-starts-it-again.pt-BR.md)). O `produce --once` e o `show-messages`, que uma pessoa ou um script executa, saem com código 1.

| Variável | Padrão | O que é |
|---|---|---|
| `POSTGRES_CONSUMER_PASSWORD` | nenhum | A senha do usuário `tremor_consumer`. Sem ela, o consumer para antes de se conectar. Só ASCII imprimível ([decisão 3](adr/0003-scram-written-in-rattle.pt-BR.md)). |
| `TREMOR_TOPIC` | `earthquakes` | O tópico: de 1 a 249 letras sem acento, algarismos, `.`, `_` ou `-`, mas não só `.` ou `..`. Só muda quando o log é outro ([decisão 41](adr/0041-the-consumer-recognizes-the-log.pt-BR.md)). |
| `TREMOR_KAFKA_PORT` | `9092` | A porta do Kafka neste computador: de 1 a 5 algarismos, e de 1 a 65535. |
| `TREMOR_POSTGRES_PORT` | `5432` | A porta do PostgreSQL neste computador, com a mesma regra. |

O endereço é sempre `127.0.0.1`, o banco é `tremor` e a partição é a 0. Nenhuma variável do próprio PostgreSQL, como `PGHOSTADDR`, muda a conexão. Para iniciar o de Python, em `python/`: `uv run --env-file ../.env consume`. O de Go, em `go/`: `(set -a; . ../.env; go run ./cmd/consume)`. O de Rattle, em `rattle/`, no computador que tem o compilador: `bazel build //consumer/program:consume`, e depois `(set -a; . ../.env; bazel-bin/consumer/program/consume)`. Só um consumer roda de cada vez.

### Em um contêiner

Os três também têm uma imagem: `consume-go`, `consume-python` e `consume-rattle`. Na raiz do projeto, com o Kafka e o PostgreSQL rodando e o `.env` pronto, estes comandos constroem e iniciam o de Go, mostram o log e o param. Para o de Python, só o nome muda:

```bash
docker compose --env-file .env -f docker/docker-compose.yml up --detach --build consume-go
docker compose --env-file .env -f docker/docker-compose.yml logs --follow consume-go
docker compose --env-file .env -f docker/docker-compose.yml stop consume-go
```

A imagem do de Rattle tem um comando próprio, porque o programa vem do compilador, e não do Docker. Ele só funciona no computador que tem o compilador, sem mudança fora do Git e com o programa já feito. O log e a parada são como acima, com `consume-rattle`:

```bash
scripts/build_rattle_image.sh consume-rattle
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

As etiquetas dela dizem de onde o programa vem: o commit deste projeto e o do Rattle, o SHA-256 do compilador e o do programa, e o pull request com a saída das provas. O CI não constrói esta imagem. Ele testa a pública, e falha se o que ela usa de `rattle/` não for igual ao do commit da etiqueta dela.

As três também são públicas, nos [pacotes do projeto](https://github.com/nielsencampos?tab=packages&repo_name=rattle-streaming-poc), para x86-64, e o [diário](journal/phase-6.pt-BR.md#as-seis-imagens-são-públicas) tem os digests das de hoje. Assim, a do Rattle também roda em um computador sem o compilador. O segundo comando dá a ela o nome que o Compose procura:

```bash
docker pull ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal
docker tag ghcr.io/nielsencampos/tremor-consumer-rattle:phase6-pre-rehearsal tremor-consumer-rattle:phase-6
docker compose --env-file .env -f docker/docker-compose.yml up --detach consume-rattle
```

Nenhum deles sobe com os outros: cada um só pelo nome. O Docker o inicia de novo se ele morrer ou quebrar, e o deixa em paz depois do `stop`, ou se ele parar por conta própria, como na [decisão 44](adr/0044-when-docker-starts-it-again.pt-BR.md). O `docker run --env-file` não faz o mesmo: ele mantém as aspas do `.env` como parte da senha, e o Compose as tira.

## Frases do log

A [decisão 45](adr/0045-one-line-that-may-be-lost.pt-BR.md) diz como uma linha é escrita. Estes são os textos, depois do nível. As palavras em maiúsculas mudam.

| Nível | Frase | Quando |
|---|---|---|
| `INFO` | `started: topic TOPIC, from the start` | Nada foi salvo deste tópico até hoje. |
| `INFO` | `started: topic TOPIC, from offset OFFSET` | Segue de onde parou. |
| `INFO` | `batch saved: RECORDS records, next offset OFFSET, MS ms` | Uma linha para cada parte, quando ela inteira está salva. Uma parte tem até 1.000 records, e normalmente é uma transação ([decisão 40](adr/0040-a-large-response-is-saved-in-parts.pt-BR.md)). `RECORDS` conta os salvos e os recusados. |
| `INFO` | `stopped: a signal asked for it` | SIGTERM ou SIGINT. |
| `WARNING` | `refused: offset OFFSET, REASON` | Uma linha para cada record recusado, antes da linha da parte dele. `REASON` é um dos motivos da [lista](message-format.pt-BR.md#o-que-um-consumer-recusa-e-em-que-ordem). |
| `WARNING` | `trying again in SECONDS s: WHY` | O PostgreSQL não aceitou uma parte, ou não está lá quando o consumer inicia, e isso pode passar. Depois de um sinal não há linha, porque não há outra tentativa. Se a resposta de um `COMMIT` se perde, o de Rattle tenta de novo na hora, sem linha, e só escreve isto e espera na segunda vez seguida. Os de Python e Go fazem isso já na primeira. Se só uma recusa, ou a linha do offset, já estava lá, é o contrário: o de Python escreve isto e espera, e os outros tentam de novo na hora ([decisão 61](adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md)). |
| `WARNING` | `Kafka: WHY` | Um problema com o Kafka que passa. O cliente se conecta de novo sozinho. Cada tipo de erro sai uma vez em uma queda, e de novo a cada 30 segundos enquanto ela dura. Para o de Rattle, uma queda termina com qualquer leitura boa, mesmo vazia. Para os de Python e Go, ela termina quando chega algo novo do tópico: uma segunda queda antes disso é a mesma. |
| `WARNING` | `LINES log lines lost` | Linhas que não acharam espaço, como explicado abaixo. |
| `ERROR` | `stopped: WHY` | Parou de vez, e alguém precisa olhar. |

`MS` é o tempo da última tentativa, em milissegundos inteiros, arredondado para baixo: do começo dela, com a conexão nova se foi preciso, até a resposta ao `COMMIT`. Se a tentativa só descobriu que a parte já estava salva, ela termina quando isso é conhecido.

**Uma parte já salva até o meio** ([decisão 42](adr/0042-after-not-known-read-the-offset.pt-BR.md)) só ganha linhas quando o resto também está salvo: uma para cada record recusado, e um só `batch saved`, que conta todos.

## Por que parou

O que vem depois de `stopped: `, como erro. O código do programa é 0 em todos ([decisão 44](adr/0044-when-docker-starts-it-again.pt-BR.md)).

| Frase | Quando |
|---|---|
| `POSTGRES_CONSUMER_PASSWORD is missing or empty` | Não há senha. |
| `POSTGRES_CONSUMER_PASSWORD has a character that is not printable ASCII` | Qualquer caractere que não está entre o espaço e o `~`. |
| `TREMOR_TOPIC is not a name of a topic` | Não segue a [regra](#configuração). |
| `TREMOR_KAFKA_PORT is not a port` | O mesmo. |
| `TREMOR_POSTGRES_PORT is not a port` | O mesmo. |
| `offset OFFSET: version VERSION is unknown` | Uma mensagem de outra versão. Tudo antes dela está salvo. |
| `the record at offset OFFSET is not the one that was saved: the topic was made again, or lost its end` | Outro log ([decisão 41](adr/0041-the-consumer-recognizes-the-log.pt-BR.md)). |
| `offset OFFSET is not in the log, WHY` | O log é mais curto do que o que foi salvo, ou o começo dele sumiu. Se nenhum record chegou ainda, o de Python escreve `of the start` no lugar do número. |
| `there is no partition 0 of a topic TOPIC` | Por 60 segundos. |
| `a refused record from OFFSET to OFFSET is already there, and the offset is not: is it another log with the same name?` | Também outro log ([decisão 47](adr/0047-a-row-that-is-already-there.pt-BR.md)). Os dois são o primeiro e o último record da parte. Se a parte já estava salva até o meio, o de Rattle começa no primeiro record que falta. |
| `the offset is OFFSET, and not from OFFSET to OFFSET: somebody else moves it` | Dois consumers ao mesmo tempo. O primeiro `OFFSET` é o do banco, ou `missing` se a linha sumiu. O segundo é o que estava salvo antes da parte, ou o do primeiro record dela se nada estava. O terceiro é o seguinte ao último record dela. Se a parte já estava salva até o meio, o segundo é onde ela parou, mas no de Go ele ainda é o de antes da parte. |
| `Kafka: WHY` | O Kafka ou o cliente dele deu um erro que não passa. |
| `PostgreSQL CODE: WHY` | O PostgreSQL deu um erro que não passa. `CODE` tem 5 caracteres, ou é `connection` se não houver código. |

Onde há `WHY`, cada consumer tem as palavras do próprio cliente. Nenhuma frase tem uma senha, nem nada de uma mensagem, e a de uma variável errada nunca tem o valor dela. De um erro do PostgreSQL, os de Python e Go só escrevem a mensagem principal: o detalhe tem a linha inteira.

O de Rattle não escreve nada dessa mensagem, porque ela também pode ter valores. O `WHY` dele tem palavras próprias, conforme o código: `the password is wrong` (`28P01`), `it was told to stop` (`57P01`), `it is starting or stopping` (`57P03`), `a table is missing` (`42P01`), `the user may not do this` (`42501`), e `it gave this error` para qualquer outro. Se o código não tiver 5 letras maiúsculas ou dígitos, `connection` fica no lugar dele.

Mais duas frases, também como erro, são para o que um novo início pode resolver. O programa sai com o código 1, e o Docker o inicia de novo:

| Frase | Programa | Quando |
|---|---|---|
| `broke: KIND at PLACE` | Python e Go | Um erro que ninguém esperava. Só tem o tipo e o lugar, e nada do próprio erro. |
| `broke: records are waiting from offset OFFSET, and the client of Kafka does not bring them` | Só Go | Duas vezes seguidas, com 30 segundos entre elas, o Kafka disse que há records, e nenhum chegou ([decisão 53](adr/0053-how-go-reads-kafka.pt-BR.md)). |

O de Rattle não tem frase para isso. Ele sai com o código 1, e sem nenhuma linha, se a saída de erros estiver fechada ou se não conseguir ouvir os sinais ([decisão 61](adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md)).

## Linhas que se perderam

Isto completa a [decisão 45](adr/0045-one-line-that-may-be-lost.pt-BR.md), para os três consumers. Ela diz que a próxima linha a sair leva o número de linhas perdidas. Ele tem uma linha só dele, já que o fim de um texto longo é cortado em 512 bytes:

- Antes da próxima linha, o consumer escreve `LINES log lines lost`, como em `3 log lines lost`.
- A contagem só volta a 0 se essa linha sair.
- Se ela não sair, a próxima linha não é tentada e soma um à contagem. A própria linha da contagem nunca conta.
