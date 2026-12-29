# Arquitetura

[English](architecture.md) · **Português (Brasil)** · [Español (Latinoamérica)](architecture.es-419.md)

Como as partes se encaixam. Esta página cresce a cada pull request e diz o que já existe e o que ainda é plano. Se o Kafka é novidade para você, comece pelo [disco de vinil](kafka-on-vinyl.pt-BR.md).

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

## Contêineres

O Kafka e o PostgreSQL rodam no Docker, só nesta máquina: nenhuma porta fica aberta para a rede. O `docker/docker-compose.yml` tem as versões exatas.

```mermaid
flowchart LR
    usgs["Feeds da USGS"]
    producer["Producer<br/>Python"]
    kafka[("Kafka 4.4.0<br/>tópico earthquakes")]
    consumer["Consumers<br/>Rattle, Python e Go"]
    postgres[("PostgreSQL 19.0<br/>banco tremor")]
    mcp["Servidores MCP<br/>Rattle, Python e Go"]
    migrations["Migrations<br/>Alembic"]

    usgs --> producer --> kafka --> consumer --> postgres
    migrations --> postgres
    postgres --> mcp
```

Só um consumer roda de cada vez. O Kafka tem um nó, que é broker e controller, e nenhuma senha. Ele nunca cria um tópico sozinho: um comando cria o `earthquakes`, com uma partição, sem compressão e sem prazo de validade.

## O producer

Um programa que faz uma coisa de cada vez: espera o próximo feed, lê, envia o que é novo e aguarda o Kafka confirmar. Antes do primeiro feed, ele confere a sua [configuração](consumer.pt-BR.md#configuração), com as regras do consumer.

```mermaid
flowchart TD
    wait["Esperar o próximo feed"]
    ask["Pedir à USGS, só se mudou"]
    read["Ler cada evento com Decimal"]
    bad["Registrar e contar o malformado"]
    known{"Já foi enviado?"}
    send["Codificar e enviar ao Kafka"]
    confirmed{"O broker confirmou?"}
    remember["Guardar como enviado"]
    again["Pedir o feed inteiro da próxima vez"]

    wait --> ask
    ask -->|"304"| wait
    ask -->|"sem resposta ou erro: esperar mais"| wait
    ask -->|"200"| read
    read --> bad
    read --> known
    known -->|"sim"| wait
    known -->|"não"| send --> confirmed
    confirmed -->|"sim"| remember --> wait
    confirmed -->|"não"| again --> wait
```

O que foi enviado fica só na memória. Se o Kafka não confirma em 30 segundos, o programa desiste daquele producer e cria outro, porque a biblioteca pode nunca mais conectar. Depois de reiniciar, tudo o que está nos feeds vai de novo, e o consumer ignora o que já tem. O [formato da mensagem](message-format.pt-BR.md) descreve os bytes, e as decisões [11](adr/0011-confluent-kafka-for-the-producer.pt-BR.md), [12](adr/0012-a-binary-message-of-our-own.pt-BR.md) e [13](adr/0013-two-feeds-the-day-and-the-week.pt-BR.md) dizem por que é assim.

## O cliente Kafka

Uma biblioteca em Rattle, que lê uma partição do Kafka em 127.0.0.1. O programa que a usa entrega uma função que salva records e outra que ouve o que acontece, e nunca escreve o loop.

```mermaid
flowchart TD
    open["Conecta, e pergunta as versões,<br/>o líder e, na primeira vez,<br/>o começo do log"]
    ask["Pede records a partir de um offset"]
    save["A função do programa os salva"]
    wait["Conta o que houve, e espera:<br/>100 ms, até 5 s"]
    stop["Fecha, e devolve<br/>o offset que está salvo"]

    open --> ask
    ask -->|"records, conferidos"| save
    save -->|"salvos"| ask
    save -->|"tentar de novo, após uma espera"| save
    save -->|"parar"| stop
    open -->|"um erro que passa"| wait
    ask -->|"um erro que passa"| wait
    wait --> open
    ask -->|"um erro que não passa"| stop
```

O SIGTERM encerra qualquer espera na hora. Enquanto a função trabalha, o cliente espera a resposta dela. O offset só anda quando a função diz que salvou, então depois de uma queda os mesmos records vêm de novo, e a função tem de salvar os records e o offset juntos. É o próprio Kafka que espera para juntar records, então o cliente não guarda nada entre dois pedidos. As decisões [17](adr/0017-the-function-says-how-far-it-saved.pt-BR.md) a [27](adr/0027-records-of-aborted-transactions-come-too.pt-BR.md) têm os motivos, e a [22](adr/0022-where-the-client-connects-and-starts.pt-BR.md) tem o ponto cego dele.

## O cliente PostgreSQL

Uma biblioteca em Rattle, que salva no PostgreSQL deste computador, com uma conexão e um lote de cada vez. O programa entrega todos os comandos quando ela abre, e cada `save` é uma transação.

```mermaid
flowchart TD
    open["Conecta, entra e prepara<br/>os comandos e as perguntas"]
    read["Pergunta o offset"]
    send["BEGIN, e depois os comandos<br/>em grupos de até 1.000"]
    commit["COMMIT, sozinho"]
    saved["Salvo"]
    undone["Não salvo: fecha"]
    unknown["Não se sabe: fecha, e<br/>lê o offset de novo"]

    open --> read --> send
    send -->|"todas as respostas certas"| commit
    send -->|"um erro, um número errado de linhas,<br/>ou a conexão quebra"| undone
    commit -->|"COMMIT"| saved
    commit -->|"ROLLBACK, ou um ERROR"| undone
    commit -->|"qualquer outra coisa"| unknown
    saved --> send
```

O cliente pode entrar com uma senha, pelo `tremor_pg/scram`. Está provado que assim nenhum comando vai para o servidor antes da assinatura certa dele ([decisão 36](adr/0036-only-a-server-that-signs.pt-BR.md)). Com um PostgreSQL 19 real, uma senha errada para o cliente depois de uma tentativa, e ele não envia nenhuma prova a um servidor que não pede SCRAM. Se o programa quiser, o cliente também pede para não ler tabelas inteiras, ao entrar ([decisão 55](adr/0055-the-client-asks-not-to-read-whole-tables.pt-BR.md)). O programa também entrega as perguntas ao abrir, e escolhe uma pelo nome. Está provado que só sai uma pergunta dessa lista ([decisão 67](adr/0067-many-questions-by-their-names.pt-BR.md)). O SIGTERM interrompe a abertura e a pergunta na hora, mas não uma transação, que termina por si ou pelo seu tempo limite. As decisões [28](adr/0028-commit-goes-alone.pt-BR.md) a [35](adr/0035-a-signal-does-not-stop-a-save.pt-BR.md) têm os motivos.

### Quando ninguém sabe

Se algo quebra entre o envio do `COMMIT` e a resposta dele, o cliente diz "não se sabe". Está provado que ele nunca diz "salvo" ou "não salvo" nesse caso. O que vem depois foi visto com um PostgreSQL 19 real:

```mermaid
sequenceDiagram
    participant A as Primeira conexão
    participant P as PostgreSQL
    participant B as Conexão nova

    A->>P: O lote, e next de 0 para 3
    A->>P: COMMIT
    Note over A,P: A conexão quebra: não se sabe
    B->>P: Qual é o offset?
    P->>B: 0
    B->>P: UPDATE … SET next = 3 WHERE next = 0
    Note over P,B: Espera a primeira
    P->>P: O primeiro COMMIT termina: next é 3
    P->>B: UPDATE 0
    Note over P,B: Nenhuma linha tinha 0: não salva de novo
```

A conexão nova leu um offset antigo, então ler de novo não diz como a primeira tentativa terminou. Quem resolve é o `WHERE`: a segunda tentativa encontra outro número, muda 0 linhas, e o cliente não envia o `COMMIT` dela. Se a primeira tentativa não tivesse sido salva, a segunda teria passado. Nos dois casos, o lote fica lá uma vez. O cliente recusa o número errado de linhas, e isso está provado. O `WHERE` fica no SQL do programa: o consumer em Rattle o tem em `rattle/consumer`, testado com um PostgreSQL real ([decisão 56](adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)).

## O consumer

O programa que junta os dois clientes. Ele é em Rattle, e outros dois, em Python e em Go, seguem as mesmas regras para conferi-lo. Só um roda de cada vez.

```mermaid
flowchart TD
    start["Lê o offset e o último record<br/>no PostgreSQL"]
    same{"O Kafka ainda tem<br/>esse mesmo record?"}
    check["Confere cada record:<br/>salva, recusa ou para"]
    part["Uma transação: até 1.000 records,<br/>e o offset depois deles"]
    again["Abre outra conexão<br/>e lê o offset de novo"]
    stop["Para, e diz por quê"]

    start -->|"nada foi salvo ainda"| check
    start --> same
    same -->|"sim"| check
    same -->|"não: é outro log"| stop
    check --> part
    check -->|"versão desconhecida, depois<br/>de salvar tudo antes dela"| stop
    part -->|"salvo"| check
    part -->|"não salvo, mas pode passar,<br/>ou não se sabe"| again
    part -->|"um erro que não passa"| stop
    again -->|"está lá, inteira ou<br/>até o meio"| check
    again -->|"não está lá"| part
    again -->|"outro programa<br/>mudou o offset"| stop
```

- **No início,** ele pede ao Kafka o último record que foi salvo, e não o próximo. Se o record que vem tem outro offset, horário ou chave, o log é outro, e o consumer para ([41](adr/0041-the-consumer-recognizes-the-log.pt-BR.md)).
- **Cada parte** tem até 1.000 records, e os eventos, as recusas e o offset dela vão em uma transação ([40](adr/0040-a-large-response-is-saved-in-parts.pt-BR.md)). O de Rattle tem 8 segundos para a tentativa toda, com a conexão nova ([59](adr/0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md)).
- **Depois de "não se sabe",** e de qualquer outra falha que pode passar, quem decide é o offset do banco ([42](adr/0042-after-not-known-read-the-offset.pt-BR.md)). Os de Rattle e Python o leem toda vez. O de Go só faz isso quando não sabe o que está salvo, porque o `WHERE` do comando recusa um offset errado. Se uma recusa já estava lá e o offset não mudou, é outro log com o mesmo nome, e o consumer para ([47](adr/0047-a-row-that-is-already-there.pt-BR.md)).
- **No Rattle,** o offset do banco e a posição do cliente Kafka são dois números ([57](adr/0057-the-database-and-the-client-have-two-offsets.pt-BR.md)). Está provado que só uma resposta do PostgreSQL muda os dois, menos em três linhas que só os testes veem. O log, as esperas no início e o fim do programa são só testados ([61](adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md)).

A [página do consumer](consumer.pt-BR.md) tem a configuração e todas as frases do log.

## O banco de dados

```mermaid
erDiagram
    earthquakes ||--|{ earthquake_revisions : "event_id"
    earthquakes }o--o| earthquakes : "superseded_by"
    consumer_offsets ||--o{ rejected_events : "topic, partition_id"
```

Cada programa tem o seu usuário, com o que o trabalho dele precisa e nada além. O dos consumers tem também uma configuração de como o PostgreSQL planeja os comandos deles ([ADR 62](adr/0062-general-plans-for-the-consumers.pt-BR.md)). O offset fica no banco, ao lado dos eventos ([ADR 5](adr/0005-the-offset-lives-with-the-data.pt-BR.md)).

```mermaid
flowchart LR
    owner(["tremor_owner"])
    consumer(["tremor_consumer"])
    mcp(["tremor_mcp"])
    schema["schema public"]
    events["earthquakes<br/>earthquake_revisions"]
    rejected["rejected_events"]
    offsets["consumer_offsets"]

    owner -->|"cria tudo"| schema
    consumer -->|"lê e grava"| events
    consumer -->|"lê e grava"| offsets
    consumer -->|"só acrescenta"| rejected
    mcp -->|"só lê"| events
    mcp -->|"só lê"| rejected
```

O [modelo de dados](data-model.pt-BR.md) descreve cada tabela, coluna e permissão.

## O servidor MCP

O programa que um assistente de IA inicia para perguntar sobre os terremotos. São três, em Rattle, Python e Go, com as mesmas sete ferramentas e o mesmo SQL. Cada um lê linhas da sua entrada padrão, e escreve as respostas na sua saída padrão.

```mermaid
flowchart TD
    line["Chega uma linha"]
    kind{"O que ela pede?"}
    protocol["Responder, sem o banco"]
    values{"Cada valor está<br/>dentro dos limites?"}
    wrong["Dizer o que está errado"]
    ask["Uma das oito consultas<br/>do contrato, com os<br/>valores separados do SQL"]
    answer["Entregar o texto que<br/>o PostgreSQL escreveu"]

    line --> kind
    kind -->|"o protocolo, ou<br/>a lista de ferramentas"| protocol
    kind -->|"uma ferramenta"| values
    values -->|"não"| wrong
    values -->|"sim"| ask --> answer
```

O PostgreSQL escreve o texto da resposta, então os três dão os mesmos bytes ([64](adr/0064-postgresql-writes-the-answer.pt-BR.md)). Se a conexão cai, uma pergunta é repetida uma vez ([66](adr/0066-a-question-is-repeated-once.pt-BR.md)). O do Rattle tem o seu próprio leitor e escritor de JSON e o seu próprio protocolo, e está provado que uma pergunta só vai ao PostgreSQL por uma linha boa da entrada. Os de Python e de Go usam a biblioteca oficial de cada linguagem. A [página dos servidores](mcp.pt-BR.md) tem as ferramentas, os erros e como iniciar um.

## A árvore do projeto

Todas as pastas dos dois primeiros níveis, e os arquivos que mais importam. O `scripts/check_docs.py` falha se faltar uma pasta aqui, ou se algo daqui não existir.

```text
.claude/                 para os assistentes de IA
  skills/                as revisões deste projeto e as skills do Rattle
.github/                 o que o GitHub lê
  ISSUE_TEMPLATE/        avisa que nenhuma issue é lida
  workflows/             o CI
    ci.yml               as verificações de cada pull request
assets/                  o logo
docker/                  Kafka, PostgreSQL e as imagens, só nesta máquina
  consumer-go.Dockerfile a imagem do consumer em Go
  consumer-python.Dockerfile a imagem do consumer em Python
  consumer-rattle.Dockerfile a imagem do consumer em Rattle
  docker-compose.yml     as imagens, as portas e o tópico
  mcp-go.Dockerfile      a imagem do servidor MCP em Go
  mcp-python.Dockerfile  a imagem do servidor MCP em Python
  mcp-rattle.Dockerfile  a imagem do servidor MCP em Rattle
  postgres/              cria os três usuários do banco
  rattle-compiler.Dockerfile o compilador do Rattle, para repetir as provas
  rattle-compiler.sh     roda as provas, dentro dessa imagem
docs/                    os textos, cada um em três idiomas
  adr/                   as decisões, com os motivos
  images/                os gráficos e a foto do artigo
  journal/               o que aconteceu em cada fase
  consumer.md            a configuração e o log dos três consumers
  data-model.md          cada tabela e coluna
  mcp.md                 as tools, as respostas e os erros dos servidores MCP
  message-format.md      a mensagem, byte a byte, e o que é recusado
  metrics.md             o tamanho e o custo das provas
  plan.md                as fases, e o que foi decidido
  poc-article.md         a história do projeto, contada pelo mantenedor
  poc-report.md          o relatório final
go/                      o que confere os programas em Rattle, em Go
  cmd/                   o consumer, o servidor MCP e um cliente para uma captura
  internal/              as partes: ler, conferir, salvar, responder e o log
measurements/            números brutos e logs do que foi medido
  phase-5/               a velocidade dos consumers
  phase-6/               o ensaio, com os servidores MCP
  phase-7/               as nove execuções dos três consumers
notebooks/               olha para os resultados de novo, com pandas
python/                  o producer, e o que confere os programas em Rattle
  migrations/            as tabelas, um passo de cada vez
  src/                   o producer, o consumer e o servidor MCP
  tests/                 os testes deles, e os dos scripts
rattle/                  o que é provado
  consumer/              o consumer: partes, offset, configuração e programa
  event/                 lê cada mensagem, e salva, recusa ou para
  here/                  a primeira prova, uma saudação por TCP
  json/                  lê e escreve JSON, para o servidor MCP
  line/                  o socket dos dois clientes, com limite de tempo
  log/                   as linhas de log
  mcp/                   o servidor MCP: ferramentas, perguntas, entrada, saída e programa
  tremor_kafka/          o cliente Kafka: mensagens, CRC32C e o laço
  tremor_mcp/            lê as linhas de um assistente de IA e escreve as respostas
  tremor_pg/             o cliente PostgreSQL: mensagens, senha e sessão
  wire/                  inteiros e bytes, nunca além do fim
scripts/                 as verificações e as capturas
  build_compiler_image.sh a imagem com o compilador
  build_rattle_image.sh  as duas imagens em Rattle
  check_docs.py          os links, os idiomas e esta árvore
  check_go.sh            todas as verificações do Go
  check_rattle.sh        todas as provas, com o compilador
  compare_consumers.py   se os consumers deixam o mesmo
  compare_mcp.py         se os servidores MCP respondem o mesmo
  rehearse.py            roda e mede as imagens dos três consumers, com o catálogo inteiro
  rehearse_mcp.py        faz perguntas aos servidores MCP sobre o catálogo inteiro
site/                    o site, feito a partir destes textos
  src/                   as cores, e o que as páginas têm em comum
  home.md                a página inicial
testdata/                exemplos que todas as linguagens usam
  kafka-4.4.0/           os bytes de um Kafka real
  mcp-v1/                as perguntas e respostas dos servidores MCP
  postgres-19.0/         os bytes de um PostgreSQL real
.env.example             a configuração, para copiar para .env
CLAUDE.md                as regras do projeto, e todos os comandos
README.md                por onde começar
```

## O que existe hoje

| Parte | Escrita em | Fase | Situação |
|---|---|---|---|
| Checagens dos textos e dos docs | Python | 1 | Pronta |
| As provas em um comando, e a busca por buracos e axiomas | Bash e Python | 2 | Pronta |
| Bytes na rede: inteiros, varints, um leitor que nunca passa do fim | Rattle | 2 | Provada |
| CRC32C de um record batch, com uma tabela | Rattle | 2 | Provada |
| Cabeçalhos de requisição e de resposta, e ApiVersions v3 | Rattle | 2 | Provada, e testada com um broker real |
| Metadata v4 e ListOffsets v1 | Rattle | 2 | Provada, e testada com um broker real |
| Record batch v2, com o seu CRC32C | Rattle | 2 | Provada, e testada com um broker real |
| Fetch v4 | Rattle | 2 | Provada, e testada com um broker real |
| Kafka, PostgreSQL e as tabelas | Docker e SQL | 1 | Pronta |
| Producer | Python | 1 | Pronta |
| Site | Astro e Starlight | 7, adiantada | Pronta |
| Cliente Kafka | Rattle | 3 | Provada, e testada com um broker real |
| A biblioteca do socket dos dois clientes: abre, espera com limite de tempo e fecha | Rattle | 4 | Provado, e testado pelo cliente Kafka |
| As mensagens do PostgreSQL, em bytes | Rattle | 4 | Provadas, e testadas com os bytes da libpq e de um servidor real |
| As regras de uma sessão com o PostgreSQL, sem IO | Rattle | 4 | Provadas, e testadas com as respostas de um servidor real |
| Cliente PostgreSQL | Rattle | 4 | Provado, e testado com um servidor real que para e morre |
| As linhas de log dos programas | Rattle | 5 | Provado, e testado com um pipe cheio, um fechado e um disco cheio |
| As mensagens do tópico, dos bytes aos campos | Rattle | 5 | Provado, e testado com os exemplos compartilhados e com o UTF-8 do Python |
| O validador, que salva, recusa ou para | Rattle | 5 | Provado, e testado com os records dos três consumers |
| O que o consumer em Rattle salva no PostgreSQL, em partes | Rattle | 5 | Os comandos estão provados, e o SQL deles, testado com um PostgreSQL real |
| O que o consumer em Rattle faz depois de cada parte, e o que diz ao cliente do Kafka | Rattle | 5 | Provado, sem IO |
| As configurações e as frases do log do consumer em Rattle | Rattle | 5 | As configurações estão provadas, e as frases, testadas com a página |
| Como o consumer em Rattle lê o offset dele, e tenta salvar uma parte em 8 segundos | Rattle | 5 | Provado, e testado com um PostgreSQL real atrás de uma rede ruim |
| O programa do consumer em Rattle | Rattle | 5 | O caminho do offset está provado, e o programa, testado com um Kafka e um PostgreSQL reais. Ele também foi morto, e os servidores dele, parados, mortos e congelados |
| As verificações de cada record, para o consumer em Python | Python | 5 | Testadas com os exemplos compartilhados |
| O que o consumer em Python salva no PostgreSQL, em partes | Python | 5 | Testado com um PostgreSQL real |
| O programa do consumer em Python | Python | 5 | Testado com um Kafka e um PostgreSQL reais, também parados e mortos |
| As verificações de cada record e as linhas de log, para o consumer em Go | Go | 5 | Testadas com os exemplos compartilhados |
| O que o consumer em Go salva no PostgreSQL, em partes | Go | 5 | Testado com um PostgreSQL real |
| O programa do consumer em Go | Go | 5 | Testado com um Kafka e um PostgreSQL reais, também parados e mortos |
| As imagens dos três consumers | Docker | 5 | Testadas em contêineres reais, também parados e mortos. O CI testa a pública do consumer em Rattle, e só a máquina que tem o compilador a constrói |
| As imagens dos três servidores MCP | Docker | 6 | Iguais ao contrato, em um contêiner real. O CI testa a pública do servidor em Rattle, como a do consumer |
| Uma imagem com o compilador, para repetir as provas | Docker | 5 | Todas as provas rodaram nela, do zero. O CI não a constrói |
| A comparação do que os consumers deixam | Python | 5 | O resultado dos três é igual, também com o catálogo inteiro da USGS. Também testada com outros errados |
| O servidor MCP em Python | Python | 6 | Testado com um PostgreSQL de verdade, também com a conexão cortada e muda |
| A comparação dos servidores MCP | Python | 6 | Os três respondem como o contrato diz. Também testada com errados |
| O servidor MCP em Go | Go | 6 | Testado com um PostgreSQL de verdade, também com a conexão cortada e muda |
| A leitura e a escrita de JSON, para o servidor MCP em Rattle | Rattle | 6 | Provadas, com os textos sempre em UTF-8, e testadas com exemplos compartilhados, com o JSON do Python e com um milhão de listas, uma dentro da outra |
| O protocolo MCP, para o servidor em Rattle: o que cada linha pede, e a resposta | Rattle | 6 | Provado, e testado com as linhas dos clientes oficiais, as respostas dos nossos servidores em Python e Go, e os modelos oficiais |
| O que cada ferramenta do servidor MCP em Rattle recebe, pergunta e diz, sem IO | Rattle | 6 | Provado, e testado com os casos, as configurações e as frases do contrato |
| O servidor MCP em Rattle | Rattle | 6 | Provado, no programa inteiro: uma pergunta só vai ao PostgreSQL se veio de uma linha boa da entrada. Testado com um PostgreSQL de verdade, com os sinais, e com uma entrada e uma saída que terminam ou travam |

Os motivos de cada escolha estão nas [decisões](adr/README.pt-BR.md), e a ordem do trabalho está no [plano](plan.pt-BR.md).
