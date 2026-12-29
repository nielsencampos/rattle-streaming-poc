# Plano

[English](plan.md) · **Português (Brasil)** · [Español (Latinoamérica)](plan.es-419.md)

Situação: **aprovado** pelo mantenedor em 23/12/2026. As Fases 0 e 1 estão prontas, na release [v0.0.0](https://github.com/nielsencampos/rattle-streaming-poc/releases/tag/v0.0.0), e as Fases 2 a 6 também estão prontas. Só falta a Fase 7.
A versão final será a `v0.5.0`, com o nome `Yes, it was myyyyyyy waaaaaaay!`.
Toda sessão de execução lê este arquivo antes de começar.

## Regras para todas as fases

- Uma branch e um pull request por mudança, sempre pequenos. Nada vai direto para a `main`. A descrição diz o que mudou e por quê. Só o mantenedor aprova merges e tags.
- Todo arquivo, classe e função tem docstring, em inglês: `"""` em Python, `//!` e `///` em Rattle, um comentário no topo de cada arquivo AnTT e um comentário em cada definição e lema.
- Nada de `latest`: imagens por tag e digest, pacotes por versão exata, Rattle por commit.
- Nenhum segredo no repositório, nenhum SQL montado com textos, nenhuma FFI, nenhum `proved = False`, nenhum axioma, nenhuma lacuna (`?`) em uma fase terminada.
- Antes de cada pull request: ADRs, o diário da fase, as métricas das provas e `docs/architecture.md`, em inglês, português e espanhol.
- Números dos ADRs: de 0001 a 0009 são da Fase 0, de 0010 a 0013 são da Fase 1, de 0014 a 0016 são da Fase 2, de 0017 a 0027 são da Fase 3, de 0028 a 0038 são da Fase 4, de 0039 a 0063 são da Fase 5, de 0064 a 0072 são da Fase 6, e a Fase 7 começa em 0073.
- Checagens: `bazel build` de todos os alvos em Rattle, ruff, mypy, pytest com cobertura, codespell, LanguageTool.
- As checagens de texto vêm primeiro: codespell e LanguageTool são a primeira coisa que a Fase 1 monta, antes de qualquer outro código, e também conferem os docs que já existem.
- Duas skills de revisão, `ponytail-review` e `ponytail-audit`, ficam em `.claude/skills/`, adaptadas do Dummy User Manager para esta stack. A `ponytail-review` roda em cada pull request antes de o mantenedor ler, e a `ponytail-audit` roda no fim de cada fase. Na Fase 7, as duas rodam em cada pull request. Elas só apontam problemas. A Fase 1 traz as duas, e a Fase 2 acrescenta o que o Rattle precisa.

## Fases

- [x] **0. Reconhecimento.** Rattle compilado em duas máquinas, três exemplos dele e o de TCP provados, o diário. Pronta em 23/12/2026 ([diário](journal/phase-0.pt-BR.md)).
- [x] **1. Infra e producer.** Compose, migrations, producer, formato da mensagem em Python, catálogo de dados. Pronta em 23/12/2026 ([diário](journal/phase-1.pt-BR.md)).
- [x] **2. Codec do Kafka** (Rattle). Primitivos, cabeçalhos, as quatro APIs, record batch v2, CRC32C. Pronta em 24/12/2026 ([diário](journal/phase-2.pt-BR.md)).
- [x] **3. Cliente Kafka** (Rattle). Camada de sockets, uma partição, offset manual, teste de integração. Conecta em `127.0.0.1`, por IPv4, porque o Docker não abre a porta em `::1`. Quem usa a biblioteca nunca escreve o loop: entrega o que fazer com um lote, e a biblioteca busca, espera, reconecta e para direito. As regras dele estão [abaixo](#regras-do-cliente-kafka). Pronta em 24/12/2026 ([diário](journal/phase-3.pt-BR.md)).
- [x] **4a. Codec, sessão e cliente do PostgreSQL** (Rattle). Mensagens, protocolo estendido, estados da transação, erros, e o cliente em um socket real, ainda sem senha. Pronta em 25/12/2026 ([diário](journal/phase-4.pt-BR.md)).
- [x] **4b. SCRAM-SHA-256** (Rattle). SHA-256, HMAC, PBKDF2, Base64, a troca de mensagens, teste de integração. Com uma senha errada, o cliente para e não tenta de novo. Pronta em 25/12/2026 ([diário](journal/phase-4.pt-BR.md)).
- [x] **5. Consumer de terremotos** (Rattle). Primeiro, uma biblioteca pequena para as [linhas de log](#decisões). Depois, o validador, que também recusa um texto com o caractere zero (U+0000), porque o PostgreSQL não o aceita, uma transação por lote, teste de queda, consultas SQL e uma migration com as [horas de chegada](#horas-de-chegada). Roda como serviço: sobe com um comando, fica no ar e, ao receber SIGTERM, termina o lote e sai. Sempre exige a senha do PostgreSQL: se ela falta ou está vazia na configuração, para com um erro claro antes de abrir uma conexão. Mais dois testes: um record sem hora, enviado de propósito, porque o nosso producer sempre envia uma, e quantos eventos por segundo ele salva nas tabelas de verdade, com terremotos reais, para preparar a comparação da Fase 7. Os consumers em Python e em Go também entram nesta fase, para [conferir o de Rattle](#três-consumers-que-se-conferem). O último passo é um [ensaio da Fase 7](#um-ensaio-da-fase-7). Pronta em 28/12/2026 ([diário](journal/phase-5.pt-BR.md)).
- [x] **6. Servidores MCP** (Rattle, Go e Python, só leitura). Três servidores com as mesmas tools. O de Rattle conversa pela entrada e pela saída padrão, e precisa de um leitor e de um escritor de JSON nossos, com provas e sem recursão, e de um cliente PostgreSQL que aceite mais de uma pergunta por conexão. A provar: seja o que for que o assistente mandar, ele só envia ao PostgreSQL as consultas que estão escritas nele. Os de Go e de Python usam a biblioteca oficial de cada linguagem. A [ordem](#a-ordem-da-fase-6) diz o que vem quando. A última etapa é um [ensaio](#um-ensaio-dos-servidores-mcp). Feita em 29/12/2026 ([diário](journal/phase-6.pt-BR.md)).
- [ ] **7. Entrega.** [Relatório e artigo](#o-relatório-final), velocidade dos três consumers lado a lado, READMEs, notas da versão, revisão final do catálogo de dados. Código, testes e imagens estão congelados ([ADR 73](adr/0073-nothing-that-runs-changes.pt-BR.md)), e cada pull request passa pelas duas revisões, `ponytail-review` e `ponytail-audit`. O site foi adiantado, logo depois da Fase 0 ([diário](journal/phase-7.pt-BR.md)).

## O que o reconhecimento encontrou

### Rattle, commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`

- É o único commit, sem tag. Não encontramos binário pronto nem imagem oficial.
- O bootstrap usa Cargo e AnTT, não Bazel. O README dele pede 32 GiB de memória e fala em 4 a 6 horas em 12 núcleos. Usar o compilador pronto pede 16 GiB, AVX2 e cerca de 10 GB de disco.
- O mini PC do mantenedor (Linux, Ryzen 5 7430U com 6 núcleos e 12 threads, 61 GiB de memória) atende a isso, com mais de 300 GB de disco livre. Ele construiu o compilador das Fases 2 a 6 em 3 h 42 min 48 s, em `~/rattle`, fora do projeto.
- TCP não precisa de FFI. `std::os::linux` envolve `socket`, `connect`, `read`, `write` e `close`, e os contratos dizem os bytes exatos que cada chamada enviou e recebeu. `specs/Allows.antt` limita as chamadas que um módulo pode fazer.
- `std::net::TcpStream` não tem contrato sobre os seus bytes e precisa de `#[unconfined]`. Por isso, os clientes usam as chamadas diretas.
- Codecs e máquinas de estado podem ser `#[total]`: nunca entram em pânico e sempre terminam. Código que faz E/S não pode ser total.
- `rattle/logic/semantics/denotation/src/Sha256.antt` tem a rodada e a expansão da mensagem do SHA-256 como especificação (Apache-2.0: mantenha o aviso de licença se copiar). O exemplo da zlib não tem CRC32C.
- Um programa verificado ainda pode abortar por falta de pilha ou de heap. Nada é afirmado sobre o tempo de execução, então o SCRAM não é provado como de tempo constante.

### Kafka 4.4.0 (`apache/kafka:4.4.0`)

| API | O broker aceita | Flexível a partir de |
|---|---|---|
| ApiVersions | 0 a 5 | 3 |
| Metadata | 0 a 13 | 9 |
| ListOffsets | 1 a 11 | 6 |
| Fetch | 4 a 18 | 12 |

- O cabeçalho da resposta de ApiVersions é sempre v0, mesmo quando o corpo é flexível.
- O CRC32C cobre tudo o que vem depois do campo CRC. O byte magic é lido antes dele.
- Um batch pode ficar vazio depois da compactação, e os batches de controle nunca chegam à aplicação.

### PostgreSQL 19.0

- O protocolo 3.0 continua aceito, e a libpq ainda o pede por padrão. Usamos o 3.0.
- Depois de um erro, o servidor descarta mensagens até o `Sync` e responde a cada `Sync` com exatamente um `ReadyForQuery`.
- O SCRAM-SHA-256 usa 4.096 iterações por padrão. O servidor ignora o nome de usuário dentro da mensagem SCRAM.

### Feed da USGS, medido em 23/12/2026

- Todos os feeds de resumo são atualizados a cada minuto, com `cache-control: max-age=60`.
- Nos últimos 30 dias (10.820 eventos), a última atualização veio mais de 1 hora depois do evento em 76,7% deles, mais de 24 horas em 53,0% e mais de 7 dias em 20,0%.
- O `id` é o preferido e pode mudar com o tempo. `ids` lista todos eles, e 1.370 eventos tinham mais de um.
- 3 eventos não tinham magnitude e 2 não tinham lugar. 310 lugares tinham texto fora do ASCII, e quase todos têm vírgulas.
- Observado: magnitude de -1,33 a 7,4 e profundidade de -3,44 a 662,493 km. A USGS dá [-1, 10] e [0, 1000] como típicos, não como limites.
- As coordenadas vêm com até 13 casas decimais, então o producer precisa arredondá-las.

## Decisões

1. **Nomes:** `tremor_kafka` e `tremor_pg`.
2. **Mensagem** ([formato](message-format.pt-BR.md)): um registro binário com versão, big-endian, só com inteiros: `updated` e `time` (i64, ms), latitude e longitude (i32, milionésimos de grau), profundidade (i32, metros), magnitude (i16, centésimos, com uma flag para ausente) e, depois, textos em UTF-8 com o tamanho na frente (ID do evento, outros IDs, lugar, tipo de magnitude, tipo de evento, status, rede).
3. **Versões do Kafka:** ApiVersions v3, Metadata v4, ListOffsets v1, Fetch v4.
4. **Autenticação:** SCRAM-SHA-256, em uma fase própria (4b). Senhas em ASCII imprimível, em que o SASLprep não muda nada.
5. **Escopo do PostgreSQL:** como no briefing, sem COPY, que não tem `ON CONFLICT`. Inteiros e horários vão em formato binário.
6. **MCP:** tools escolhidas, nenhuma tool de SQL livre, as mesmas nos três servidores. O de Python usa `mcp` 2.4.1, e o de Go usa `modelcontextprotocol/go-sdk` 1.9.1. Os três respondem na versão 2026-07-28 do protocolo, que não tem troca de abertura, e na 2025-11-25, que tem. As decisões do de Rattle são os ADRs 67 a 72.
7. **Biblioteca do producer:** `confluent-kafka` 2.16.2, `compression.type=none`, e `compression.type=uncompressed` no tópico.
8. **Feed:** `all_day` a cada minuto e `all_week` a cada hora. O producer pula um par (`id`, `updated`) que já enviou.
9. **IDs trocados:** a linha com o ID antigo é marcada com `superseded_by`, na mesma transação.
10. **Limites:** latitude ±90, longitude ±180, profundidade de -10 a 1.000 km, magnitude de -3 a 10. Um evento sem magnitude é rejeitado, com o motivo.
11. **CI:** Python, docs e site no GitHub. As provas em Rattle rodam onde o compilador foi compilado, e a saída entra no pull request. A Fase 2 traz um comando único, `scripts/check_rattle.sh`, que compila e prova tudo o que é em Rattle no mini PC e escreve o resumo para colar ali: o resultado, o tempo, o commit do Rattle e o SHA-256 do compilador. Uma medida no fim da Fase 2 manteve isso ([ADR 8](adr/0008-proofs-run-outside-github.pt-BR.md)). Quando a imagem com os programas em Rattle compilados estiver publicada, o CI também os roda contra um Kafka e um PostgreSQL reais, e falha se a imagem não foi feita daquele código. Da Fase 6 em diante, essa comparação deixa de fora `rattle/json`, `rattle/tremor_mcp` e `rattle/mcp`, que o consumer não usa, e um teste falha se ele passar a usá-los. As provas continuam no mini PC. Uma imagem com o compilador pronto permite que qualquer pessoa repita as provas na própria máquina, sem precisar construir o compilador ([ADR 63](adr/0063-an-image-with-the-compiler.pt-BR.md)). O mantenedor a publicou na Fase 5, com as imagens dos consumers. A Fase 7 usa as da Fase 6, sem mudança ([ADR 73](adr/0073-nothing-that-runs-changes.pt-BR.md)).
12. **Logs:** as bibliotecas não escrevem nenhum. Cada falha é um erro com o seu próprio caso e os seus valores, e o cliente avisa o que acontece, como uma conexão perdida. Só os programas escrevem linhas de log: o consumer da Fase 5 e o servidor MCP em Rattle, com uma biblioteca pequena, `rattle/log`. Cada linha tem a hora, um nível, como informação, aviso ou erro, e o que aconteceu: um lote salvo, uma conexão perdida, um evento recusado. Um texto que vem de fora nunca consegue começar outra linha. As linhas vão para a saída de erro, porque a saída padrão de um servidor MCP é do protocolo dele, e o Docker as guarda em arquivos. Os programas em Python e em Go escrevem as mesmas linhas com o que já vem em cada linguagem. O de Go usa `log/slog`. O produtor em Python usa `logging`, mas o consumer escreve cada linha sozinho, porque uma linha não pode fazê-lo esperar ([ADR 45](adr/0045-one-line-that-may-be-lost.pt-BR.md)). Nenhum log traz uma senha ou uma mensagem do SCRAM, e um log que falha não para o consumer nem perde um evento.

### Três consumers que se conferem

Uma prova só cobre o que a especificação dela diz: se a especificação estiver errada, a prova passa do mesmo jeito. Por isso os consumers em Python e em Go, que eram da Fase 7, entram na Fase 5, enquanto o de Rattle é feito. A Fase 7 continua com as medidas de velocidade.

- **Escritos a partir dos textos:** cada um vem das decisões, do [formato da mensagem](message-format.pt-BR.md) e do [modelo de dados](data-model.pt-BR.md), sem ler o código dos outros dois. O que os textos não deixam claro vira uma pergunta para o mantenedor, e a resposta vai para os textos.
- **Os mesmos motivos:** o primeiro a ser feito escreve a lista de motivos para recusar uma mensagem e a ordem das verificações, para os três. Uma mensagem com dois defeitos tem que dar o mesmo motivo em cada um.
- **O mesmo teste:** os três leem o mesmo tópico, com mensagens boas, mensagens a recusar e IDs que mudam, cada um em um PostgreSQL vazio. No fim, as tabelas têm que ser iguais, menos `ingested_at` e `rejected_at`, que guardam a hora da gravação. Com uma mensagem de versão desconhecida, os três têm que parar no mesmo offset.
- **A ordem:** primeiro o de Python, porque o projeto já tem os testes para ele, e depois o de Go. Nenhum dos dois espera o de Rattle.
- **O que isto não diz:** o mesmo assistente de IA escreve os três, e pode cometer o mesmo erro em todos. É mais uma verificação, e não uma prova.

### Um ensaio da Fase 7

A Fase 7 mede a velocidade dos três consumers. Antes de a Fase 5 terminar, cada um roda uma vez, quase como vai rodar lá, para que o que precisa mudar apareça durante a escrita do código.

- **Antes dele, uma revisão de tudo.** Quando os três consumers estiverem prontos e deixarem as mesmas tabelas, a `ponytail-audit` lê o projeto inteiro, e pull requests pequenos corrigem o que ela achar. O SQL dos três foi posto lado a lado antes, em 26/12/2026: o mantenedor decidiu que todos usam o mesmo comando dos IDs, o do Rattle, que foi o mais rápido. Só depois vêm as imagens Docker, cada uma revisada no seu pull request.
- **Os comentários do Rattle, no formato dos do Python.** Na mesma etapa, cada `///` com uma lista passa a ter `Args:`, `Returns:` e `Raises:`, em blocos, em todos os pacotes de `rattle/`. O que não tem nome assim no Python, como as chamadas de sistema e o que não está provado, ganha um bloco próprio. Só os comentários mudam: nem o código, nem os contratos, nem as provas, e tudo é provado de novo depois. Começa por um arquivo, para ver se o `rattle_format` mantém os blocos, e o `CLAUDE.md` ganha a regra no mesmo pull request.
- **Uma árvore do projeto, no `docs/architecture.md`.** Também nesta etapa, com todas as pastas dos dois primeiros níveis e os arquivos que mais importam, cada um com uma frase que diz para que serve. Não são todos os arquivos: uma lista completa fica velha a cada pull request. O `check_docs.py` falha se a árvore citar algo que não existe, ou se deixar de fora uma dessas pastas. Quem criar, mover ou apagar algo da árvore atualiza a árvore no mesmo pull request, e o `CLAUDE.md` ganha essa regra.
- **Como na Fase 7:** um de cada vez, no mini PC, cada um no seu contêiner com 2 CPUs e no máximo 16 GiB de memória. Há um PostgreSQL e um banco só, com um schema para cada consumer, `go_1`, `python_1` e `rattle_1`, e ele é reiniciado antes de cada execução.
- **A carga:** o catálogo histórico inteiro da USGS, até o dia do download. Ele é baixado uma vez e guardado em um arquivo, fora do Git, e o repositório tem o SHA-256 dele e o programa que o baixa. As mesmas mensagens vão para os três, e o tópico é preenchido antes, então o fim é o mesmo para todos. Nada novo entra durante uma execução.
- **Antes de medir:** `SHOW plan_cache_mode`, perguntado como `tremor_consumer`, tem que responder `force_generic_plan`, ou a rodada para. Sem isso, o PostgreSQL gasta boa parte do tempo refazendo planos ([ADR 62](adr/0062-general-plans-for-the-consumers.pt-BR.md)).
- **As medidas:** eventos salvos por segundo, tempo de CPU, pico de memória e bytes gravados no disco.
- **Os arquivos que ficam:** o log inteiro de cada consumer, comprimido, e os números brutos, em `measurements/phase-5/`, neste repositório. Ninguém os edita depois da execução.
- **Ele passa se** nada estranho falha, os três deixam as mesmas tabelas, menos as horas da gravação, a contagem de cada log é a das suas tabelas, e cada registro do tópico está nas tabelas de cada um, salvo ou recusado, uma vez. Só tabelas iguais não mostrariam um registro que os três perderam. Quando um tempo é muito diferente dos outros, a causa é procurada, e ele não precisa ficar igual: pode ser o resultado. O que precisou mudar vira uma lista, no diário.
- **As tabelas ficam para uma revisão,** em um PostgreSQL que é só do ensaio. Um notebook Jupyter, em `notebooks/`, olha para elas de novo com pandas: o formato de cada tabela, as linhas lado a lado pela chave de negócio, as perdas, o tempo total e o tempo de cada lote. A Fase 7 compara as suas tabelas com SQL, sem ele ([ADR 73](adr/0073-nothing-that-runs-changes.pt-BR.md)).
- **Se uma imagem precisa mudar,** o trabalho volta: corrigir, revisar, fazer a imagem de novo e testar. Se a mudança pode afetar as medidas, os três rodam de novo, e não só o que mudou.
- **O que ele decide para a Fase 7:** quanto tempo cada execução leva com tudo e, com isso, se a carga precisa de um corte, e onde. **Decidido em 28/12/2026: o catálogo inteiro, sem corte.** Cada execução leva uns 20 minutos ([diário](journal/phase-5.pt-BR.md)).
- **O que fica para a Fase 7:** as três execuções de cada um com a ordem trocada, os servidores MCP e o relatório.
- **O que isto não diz:** qual é o mais rápido. É uma execução de cada um, e o diário dá os números com esse aviso.

### Regras do cliente Kafka

- **Nenhum loop para quem usa.** A biblioteca cuida dele. Quem usa entrega uma função, que recebe os records e responde se os salvou. O cliente só segue em frente depois de um sim. Como isso fica em Rattle está no [ADR 17](adr/0017-the-function-says-how-far-it-saved.pt-BR.md).
- **Checkpoints por tempo ou tamanho.** Quem usa escolhe quanto esperar e quantos bytes juntar, por exemplo, 5 segundos ou 1 MB, e o que vier primeiro dispara o salvamento. O próprio Kafka faz isso, com o `max_wait_ms` e o `min_bytes` do Fetch. Os records e o próximo offset são salvos juntos, nunca o offset sozinho pelo relógio. Os valores recomendados estão no [ADR 19](adr/0019-checkpoints-that-kafka-waits-for.pt-BR.md).
- **"Salvei" quer dizer salvo.** A pior falha aqui é um offset que avança sem os dados terem sido gravados. O cliente acredita na resposta da função, então o consumer da Fase 5 se protege de três formas. Ele lê a resposta ao `COMMIT`, porque o PostgreSQL responde `ROLLBACK`, sem nenhum erro, quando algo na transação tinha falhado. Ele grava o novo offset só se o do banco ainda for o último que ele confirmou, e para se não for. E, se a conexão cair antes da resposta ao `COMMIT`, ele lê de novo o offset do banco antes de dizer qualquer coisa ao cliente. Só essa leitura não basta, porque ela ainda pode dar o offset antigo: o que protege os dados é a segunda forma ([ADR 35](adr/0035-a-signal-does-not-stop-a-save.pt-BR.md)).
- **Só o que o cliente pediu.** O Kafka manda lotes inteiros, então o cliente pula os records antes do offset que pediu e esconde os lotes de controle. O próximo offset sai do lote, e não do seu último record ([ADR 16](adr/0016-the-codec-reads-all-the-client-chooses.pt-BR.md)).
- **Parar e avisar, nunca pular em silêncio.** O cliente para com um erro se o offset salvo aponta para uma parte do log que o Kafka já descartou, se um lote está corrompido ou se só chega um lote cortado. Ele não salta para outro offset por conta própria nem repete o mesmo pedido para sempre.
- **A rede é outra história.** Quando a conexão cai ou o broker está fora do ar, ele reconecta, esperando mais a cada vez, e continua do mesmo offset.
- **Um limite para cada mensagem.** O tamanho que o broker declara é comparado com um máximo antes de qualquer memória ser reservada para ele.
- **Outro log embaixo do mesmo offset.** Se o tópico for recriado, ou se o Kafka perder o fim do log, e o log depois passar do offset salvo, o cliente perde records sem nenhum aviso ([ADR 22](adr/0022-where-the-client-connects-and-starts.pt-BR.md)). No início, o consumer procura isso, e para ([ADR 41](adr/0041-the-consumer-recognizes-the-log.pt-BR.md)).
- **A hora de cada record.** O cliente a entrega com o record, porque o consumer a salva. A Fase 5 precisa dela.
- **Uma parada limpa.** Ao receber SIGTERM, ele termina os records que já entregou, fecha a conexão e sai.

### Tools do MCP

`search_earthquakes` (período, região, magnitude, limite), `largest_earthquakes` (dias, limite), `get_earthquake`, `earthquake_revisions`, `earthquake_counts` (por dia ou faixa de magnitude), `list_rejected_events`, `data_freshness`.

- **A região** é uma caixa: a menor e a maior latitude e longitude. Não há busca pelo texto do lugar.
- **Só `earthquake`** conta em `largest_earthquakes` e em `earthquake_counts`, já que a tabela também tem explosões e detonações de pedreira. A `search_earthquakes` traz todos os tipos, e diz qual é o de cada evento.
- **As mesmas regras nos três servidores.** As bibliotecas de Go e de Python conferem os valores e escrevem os erros de jeitos diferentes, então cada servidor confere os valores por conta própria. O contrato tem os limites, as respostas e os erros.

### A ordem da Fase 6

Um pull request para cada linha. Depois do contrato, o trabalho em Python, em Go e em Rattle pode andar ao mesmo tempo, em sessões separadas. O que é em Rattle é feito na máquina que tem o compilador.

1. **O contrato:** `docs/mcp.md`, com os exemplos em `testdata/`, e as decisões, a partir do ADR 64.
2. **O servidor em Python,** e o programa que faz as mesmas perguntas aos três e compara as respostas.
3. **O servidor em Go.**
4. **O cliente PostgreSQL em Rattle, com mais de uma pergunta.** Ele muda o consumer, então precisa de uma nova imagem pública dele. A imagem é feita do commit do pull request, depois das provas, e quem publica a imagem é o mantenedor. O digest dela entra no mesmo pull request, e só então vem o merge.
5. **O JSON em Rattle,** em `rattle/json`.
6. **O protocolo em Rattle,** em `rattle/tremor_mcp`: uma biblioteca que não sabe nada de terremotos.
7. **O servidor em Rattle,** em `rattle/mcp`: primeiro o que ele decide, sem entrada nem saída, e depois o programa.
8. **Uma revisão de tudo,** com a `ponytail-audit`, como antes do ensaio da Fase 5. Pull requests pequenos corrigem o que ela achar.
9. **As imagens,** já com essas correções: as dos três servidores, e novas dos consumers em Go e em Python.
10. **O ensaio.** Primeiro os consumers enchem as tabelas, na ordem Rattle, Python e Go, e depois os servidores respondem.

### Um ensaio dos servidores MCP

Antes de a Fase 6 terminar, os três servidores respondem às mesmas perguntas, quase como na Fase 7, para que o que precisa mudar apareça durante a escrita do código.

- **Os dados:** as tabelas que os consumers deixam com o catálogo inteiro da USGS, 4.762.990 eventos. O banco é só do ensaio, e os servidores entram como `tremor_mcp`.
- **Antes dele, o tempo das consultas.** Cada consulta do `tremor_mcp` para depois de 5 segundos, e não há índice por data nem por magnitude. O SQL é medido com o catálogo inteiro antes de ficar definitivo. Um índice novo também pesaria nos consumers, então é uma decisão do mantenedor.
- **Primeiro, sem IA.** Um script faz as mesmas perguntas aos três, nas duas versões do protocolo. As respostas têm de ser iguais, e iguais às de uma consulta SQL escrita à parte.
- **Perguntas erradas de propósito:** um terremoto que não existe, um valor fora dos limites, SQL no lugar de um valor, uma tool que não existe, um JSON quebrado e uma linha muito grande. Cada uma recebe um erro claro ou uma lista vazia, e o servidor continua ou sai, como o contrato diz.
- **Quedas:** o PostgreSQL para e volta entre duas perguntas, e no meio de uma.
- **Depois, com um assistente de IA,** as perguntas que o [relatório](#o-relatório-final) tem. O mantenedor as faz, e as conversas ficam guardadas.
- **As medidas:** o tempo de cada resposta, e o pico de memória de cada servidor.
- **Os arquivos que ficam:** as perguntas, as respostas e os números brutos, em `measurements/phase-6/`. Ninguém os edita depois da execução.
- **Ele passa se** as respostas sem IA são todas iguais e certas, nada estranho falha, e as tabelas são as mesmas antes e depois. Quando o assistente responde errado, a causa é procurada: o servidor, a descrição da tool ou o modelo.
- **Se algo precisa mudar,** o trabalho volta, e os três respondem de novo.
- **O que isto não diz:** qual é o mais rápido, nem que um assistente sempre entende as respostas.

## Schema

```sql
CREATE TABLE earthquakes (
    event_id      text PRIMARY KEY,
    occurred_at   timestamptz NOT NULL,
    updated_at    timestamptz NOT NULL,
    latitude      numeric(8, 6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude     numeric(9, 6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    depth_km      numeric(7, 3) NOT NULL CHECK (depth_km BETWEEN -10 AND 1000),
    magnitude     numeric(4, 2) NOT NULL CHECK (magnitude BETWEEN -3 AND 10),
    magnitude_type text,
    event_type    text NOT NULL,
    status        text NOT NULL,
    network       text NOT NULL,
    place         text,
    superseded_by text
);

COMMENT ON TABLE earthquakes IS
    'One row per earthquake, with the latest version that the USGS published.';
COMMENT ON COLUMN earthquakes.event_id IS
    'USGS id of the event, the preferred one when it was read. Also the key of the Kafka message.';
COMMENT ON COLUMN earthquakes.occurred_at IS
    'When the earthquake happened, in UTC.';
COMMENT ON COLUMN earthquakes.updated_at IS
    'When the USGS last changed this event, in UTC. A newer version replaces an older one, never the reverse.';
COMMENT ON COLUMN earthquakes.latitude IS
    'Latitude of the epicenter in decimal degrees (WGS84). Negative is south.';
COMMENT ON COLUMN earthquakes.longitude IS
    'Longitude of the epicenter in decimal degrees (WGS84). Negative is west.';
COMMENT ON COLUMN earthquakes.depth_km IS
    'Depth of the event in kilometers. Negative is above the reference level, such as inside a volcano.';
COMMENT ON COLUMN earthquakes.magnitude IS
    'Magnitude that the USGS considers official. Very small earthquakes have a negative one.';
COMMENT ON COLUMN earthquakes.magnitude_type IS
    'Method used to calculate the magnitude, such as ml, md or mww. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.event_type IS
    'Kind of seismic event, such as earthquake, quarry blast or explosion.';
COMMENT ON COLUMN earthquakes.status IS
    'Review state given by the USGS: automatic (not checked by a person) or reviewed.';
COMMENT ON COLUMN earthquakes.network IS
    'Code of the seismic network that is the preferred source, such as us, ak or nc.';
COMMENT ON COLUMN earthquakes.place IS
    'Text that describes a place near the event. Null when the USGS gives none.';
COMMENT ON COLUMN earthquakes.superseded_by IS
    'Id that replaced this one, when the USGS changed the preferred id. Null while this row is current.';

CREATE TABLE earthquake_revisions (
    event_id   text NOT NULL,
    updated_at timestamptz NOT NULL,
    magnitude  numeric(4, 2) NOT NULL,
    status     text NOT NULL,
    PRIMARY KEY (event_id, updated_at)
);

COMMENT ON TABLE earthquake_revisions IS
    'One row per version of an event that the consumer read, to show how its magnitude changed.';
COMMENT ON COLUMN earthquake_revisions.event_id IS
    'USGS id that the event had in this version.';
COMMENT ON COLUMN earthquake_revisions.updated_at IS
    'When the USGS published this version, in UTC.';
COMMENT ON COLUMN earthquake_revisions.magnitude IS
    'Magnitude in this version.';
COMMENT ON COLUMN earthquake_revisions.status IS
    'Review state in this version: automatic or reviewed.';

CREATE TABLE rejected_events (
    topic         text NOT NULL,
    partition_id  integer NOT NULL,
    record_offset bigint NOT NULL,
    reason        text NOT NULL,
    payload       bytea NOT NULL,
    rejected_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (topic, partition_id, record_offset)
);

COMMENT ON TABLE rejected_events IS
    'One row per Kafka record that the validator refused, kept so that nothing disappears in silence.';
COMMENT ON COLUMN rejected_events.topic IS
    'Kafka topic of the record.';
COMMENT ON COLUMN rejected_events.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN rejected_events.record_offset IS
    'Offset of the record in the partition. With the topic and the partition, it identifies the record.';
COMMENT ON COLUMN rejected_events.reason IS
    'Why it was refused, such as a missing magnitude or a latitude out of range.';
COMMENT ON COLUMN rejected_events.payload IS
    'Value of the record, byte for byte as it came from Kafka.';
COMMENT ON COLUMN rejected_events.rejected_at IS
    'When the transaction that refused it started, in UTC.';

CREATE TABLE consumer_offsets (
    topic        text NOT NULL,
    partition_id integer NOT NULL,
    next_offset  bigint NOT NULL,
    PRIMARY KEY (topic, partition_id)
);

COMMENT ON TABLE consumer_offsets IS
    'Where the consumer resumes in each partition. It changes in the same transaction as the events. The MCP user cannot read it.';
COMMENT ON COLUMN consumer_offsets.topic IS
    'Kafka topic.';
COMMENT ON COLUMN consumer_offsets.partition_id IS
    'Partition of the topic.';
COMMENT ON COLUMN consumer_offsets.next_offset IS
    'Offset of the next record to read: every record before it is already saved or refused.';

ALTER TABLE earthquake_revisions
    ADD COLUMN published_at timestamptz NOT NULL,
    ADD COLUMN ingested_at  timestamptz NOT NULL DEFAULT now();

COMMENT ON COLUMN earthquake_revisions.published_at IS
    'When the producer sent this version to Kafka, in UTC. It is the time that the record carries.';
COMMENT ON COLUMN earthquake_revisions.ingested_at IS
    'When the transaction that saved this version started, in UTC.';

ALTER TABLE consumer_offsets
    ADD COLUMN last_record_offset  bigint NOT NULL,
    ADD COLUMN last_record_time_ms bigint,
    ADD COLUMN last_record_key     bytea;

COMMENT ON COLUMN consumer_offsets.last_record_offset IS
    'Offset of the last record before next_offset, saved or refused. When the consumer starts, it reads that record again, to know that the log is the same.';
COMMENT ON COLUMN consumer_offsets.last_record_time_ms IS
    'Time of the last record, in milliseconds since 1970, as it came from Kafka. Null when the record has none.';
COMMENT ON COLUMN consumer_offsets.last_record_key IS
    'Key of the last record, byte for byte as it came from Kafka. Null when the record has none.';

ALTER TABLE consumer_offsets
    ADD CONSTRAINT consumer_offsets_follow CHECK (next_offset = last_record_offset + 1);

CREATE INDEX earthquakes_superseded_by_idx ON earthquakes (superseded_by)
    WHERE superseded_by IS NOT NULL;
```

- Toda tabela e toda coluna tem um `COMMENT ON`, então a descrição mora no banco. Um teste falha se faltar alguma.
- O upsert só sobrescreve quando o novo `updated_at` é mais recente.
- Uma view, `current_earthquakes`, deixa de fora as linhas com `superseded_by`. A linha com o `updated_at` mais recente é a atual, seja qual for a ordem de chegada ([ADR 6](adr/0006-an-event-may-change-its-id.pt-BR.md)).
- Os dois offsets de uma linha se seguem, e a tabela recusa qualquer outra linha ([ADR 60](adr/0060-the-two-offsets-follow-each-other.pt-BR.md)). Com um intervalo entre eles, um consumer poderia deixar registros de fora sem avisar.
- O offset avança com `UPDATE ... WHERE next_offset = <o que foi lido>`. Se nenhuma linha mudar, outro consumer chegou antes, e a transação é desfeita.
- Migrations: Alembic 1.20.1 com SQL puro, como no Dummy User Manager.

### Horas de chegada

A Fase 5 acrescenta duas colunas à `earthquake_revisions`, em uma migration nova, antes de o consumer escrever a primeira linha:

- `published_at timestamptz NOT NULL`: quando o producer mandou esta versão para o Kafka. É a hora que o record já traz.
- `ingested_at timestamptz NOT NULL DEFAULT now()`: quando começou a transação que salvou esta versão. O PostgreSQL a preenche, então o consumer não tem como esquecer.

Se a mesma versão vier de novo, a linha não muda: vale a primeira chegada. Com o `updated_at`, elas dizem de quem é o atraso: até o `published_at`, do feed e do producer; dali até o `ingested_at`, do Kafka e do consumer.

### Catálogo de dados

`docs/data-model.md`, nos três idiomas, no modelo do que existe no Dummy User Manager. A Fase 1 cria o catálogo com as migrations, toda fase que muda o schema o atualiza, e a Fase 7 o revisa.

- **Cada tabela:** o que é uma linha, quem a grava e quando ela muda ou some.
- **Cada coluna:** tipo, se pode ficar vazia e o que o vazio significa, padrão, unidade, limites e de onde vem o valor (o campo da USGS, o Kafka ou o consumer). O texto começa com o `COMMENT ON` da coluna.
- **Também:** índices e chaves com o motivo de cada um, o diagrama ER e qual usuário do banco pode ler ou gravar cada tabela.
- **Um teste** compara a página com o banco migrado, nos três idiomas, para ela não envelhecer em silêncio.

## Pastas

A [árvore do projeto](architecture.pt-BR.md#a-árvore-do-projeto) tem as pastas de hoje. Ainda vão chegar: `measurements/phase-7/`, `docs/poc-report.md` e `docs/poc-article.md`.

## O relatório final

A Fase 7 escreve o `docs/poc-report.md`, com:

- **O que cada camada pegou:** as provas, os defeitos plantados de propósito, os testes, a revisão entre duas sessões e o mantenedor, com os exemplos dos diários. E também o que uma camada deixou passar.
- **Rattle, Go e Python, lado a lado:** três consumers leem o mesmo tópico e salvam no mesmo banco do PostgreSQL, cada um no seu schema, com os mesmos limites para cada lote. A carga são terremotos reais do catálogo histórico da USGS, porque o feed é pequeno demais. Ele é baixado uma vez e guardado em um arquivo, porque a USGS revisa os seus eventos. Só o caminho inteiro é medido, em que o PostgreSQL pode ser o limite: medir à parte a leitura e a decodificação pediria código novo, e o relatório diz isso. Os números entram como são, mesmo que o Rattle perca.
  - **Um de cada vez, no mini PC:** cada consumer roda sozinho, no seu contêiner com 2 CPUs e no máximo 16 GiB de memória. O tópico é preenchido antes, e cada um lê até o fim dele. O que roda tudo também mantém o computador acordado até o fim.
  - **Três ciclos, em um só PostgreSQL e um só Kafka, desde 29/12/2026:** um ciclo é uma execução de cada programa. Há um banco só, com um schema para cada execução: `go_1`, `python_1`, `rattle_1` e assim por diante, nove no total, para que o SQL possa comparar as suas linhas. O PostgreSQL é reiniciado antes de cada execução, para que ninguém encontre a memória cheia com o trabalho do anterior. Nos dois ensaios, o primeiro a rodar em um PostgreSQL novo escreveu o dobro no disco ([diário](journal/phase-6.pt-BR.md#o-ensaio-a-carga)). Aqui só o `go_1` roda em um novo, e o relatório diz isso ao lado dos seus números.
  - **Um usuário para os consumers, e o administrador,** cada um com a sua senha, no `.env`. Os três usam o `tremor_consumer`, como na Fase 5, então os programas não mudam. Só um roda de cada vez, e o `search_path` do usuário tem só o schema daquela execução. Nenhum consumer usa o administrador, que cria os usuários e os `schemas`, diz qual schema cada execução usa, faz a limpeza que o PostgreSQL ainda tem pendente entre duas execuções, e confere os dados das nove no final. As migrations criam as tabelas, como `tremor_owner`.
  - **Cada imagem roda três vezes,** uma em cada ciclo, com a ordem trocada, porque a máquina esquenta: Go, Python, Rattle; Python, Rattle, Go; Rattle, Go, Python. Não há uma execução antes delas só para aquecer. Os tempos são comparados dentro de cada ciclo, e as tabelas das outras oito execuções com as do `go_1`, linha por linha. O relatório mostra os três números de cada uma, e não só a média.
  - **Igual para todos:** o SQL, os limites dos lotes, a validação, o que fica nas tabelas, as tabelas vazias no começo, e CPUs fixas, separadas das do Kafka e do PostgreSQL. Os contêineres usam a rede da máquina, porque o cliente em Rattle só conecta em 127.0.0.1.
  - **O mesmo SQL, desde 26/12/2026.** Cada consumer escreveu primeiro o seu, a partir das mesmas decisões e sem ler os outros, para um erro não estar em todos. As tabelas ficaram iguais, e o comando dos IDs tinha três textos com três velocidades. Na nuvem, com o mesmo cliente, 200.000 linhas e 9 rodadas de 1.000 eventos, a mediana foi de 317 ms com o texto do Rattle, 427 com o do Go e 563 com o do Python. Daqui em diante, todos usam o do Rattle, para a comparação ser dos programas. Os outros comandos fazem o mesmo. Só o Rattle transforma os inteiros em decimais dentro do SQL, e o relatório diz isso.
  - **Lotes quase iguais:** no máximo 1.000 records em cada transação. O consumer em Go também termina um lote onde termina uma resposta do Kafka, e o em Python não. Com 60.000 records, foram 61 transações contra 60, em uma execução de cada um. O relatório diz quantas cada um fez.
  - **O mesmo cuidado no código:** Go e Python seguem as regras deste repositório, cada um com as suas bibliotecas: um comentário de documentação em cada arquivo, tipo e função, funções curtas, uma verificação automática do código, testes e versões exatas. Assim, a comparação é entre três programas escritos com o mesmo cuidado.
  - **O que é medido:** mensagens salvas por segundo, tempo de CPU por milhão de mensagens, o pico de memória, e os bytes gravados no disco e o espaço que as tabelas ocupam. O tempo de cada lote e o tempo total saem do log.
  - **A comparação e os seus relatórios são em Python:** ele lê o schema de cada execução, como administrador, para as mensagens, e o Docker, durante a execução, para memória, disco e CPU. Ele mede cada consumer separado do PostgreSQL e guarda os números brutos.
  - **Um log nos três,** no mesmo formato: uma linha para cada lote salvo, com a hora, quantas mensagens e quanto demorou, e nada mais, para que o log não pese na execução. O mantenedor pode acompanhá-lo na tela, do mesmo jeito nas nove execuções, e o Docker não pode jogar fora as primeiras linhas. O relatório compara a contagem dele com a do PostgreSQL. Os nove logs ficam guardados inteiros, com os números brutos, em `measurements/phase-7/`.
  - **Os servidores MCP também,** depois das nove execuções, com os `schemas` ainda lá. Primeiro sem IA: um script faz as mesmas perguntas aos três servidores, no mesmo schema, e as respostas têm de ser iguais, e iguais às de uma consulta SQL. As perguntas a um assistente de IA são as do [ensaio da Fase 6](journal/phase-6.pt-BR.md#o-ensaio-com-um-assistente-de-ia), que o relatório mostra como exemplo, e não como comparativo: os servidores deram a ele os mesmos bytes, então perguntar de novo mediria o modelo. Elas só rodam de novo se um servidor ou a descrição de uma tool mudar: qual foi o maior terremoto da semana, quantos teve ontem, se um deles mudou de magnitude. E algumas perguntas erradas de propósito, como um terremoto que não existe, ou um pedido para apagar a tabela: o servidor tem de responder com um erro claro ou uma lista vazia, e não mudar nada.
  - **Qualquer pessoa pode repetir:** as três imagens são publicadas no registro do GitHub, com uma tag fixa, e o relatório traz os digests delas. A do Rattle leva o programa já compilado, então ninguém precisa compilar o compilador. O repositório tem o `Dockerfile` de cada uma e o que preenche o tópico, e o relatório traz o programa curto que faz as nove execuções com o `scripts/rehearse.py` como está. As imagens são para x86-64, e outra máquina dá outros números. O catálogo precisa ser baixado de novo, e a USGS o revisa, então a carga não é idêntica.
  - **Dito no relatório:** qual biblioteca cada um usa. A de Kafka para Python é escrita em C por baixo.
  - **O preço das provas:** quanto tempo cada consumer levou para ser escrito, com os seus testes, e quantos defeitos cada camada pegou. Os tempos do Rattle estão nos diários, e os de Go e de Python são anotados enquanto eles são feitos. Um assistente de IA escreve os três, nas mesmas semanas, com as decisões já tomadas e com os clientes de Kafka e de PostgreSQL em Rattle já prontos. O relatório diz isso, e conta à parte o tempo desses clientes.
  - **A escolha de Go e Python:** são o que o mantenedor usaria para entregar um serviço como este. Rust e Java também servem para isso, e ficaram de fora para a comparação caber em uma pessoa e um mini PC. É uma escolha, e não diz nada sobre essas linguagens.
  - **Os palpites, escritos em 25/12/2026, antes de qualquer execução.** O mantenedor: Rattle ganha de Go, porque as suas bibliotecas são feitas para este projeto e compiladas com o programa. O assistente de IA: Go e Rattle perto um do outro, e Python atrás, mas não longe, porque o PostgreSQL pode ser o limite. Se Rattle ganhar, o relatório diz que o motivo pode ser a biblioteca feita sob medida, e não a linguagem.
- **A linguagem, vista deste projeto:** o que ajudou no Rattle, o que atrapalhou e o que ainda falta nele, cada ponto com um exemplo dos diários: aprender a linguagem, escrever as provas, o tempo de compilação, os erros do compilador, as bibliotecas que ainda não existem e a velocidade.
- **O que é preciso para repetir isto:** as duas máquinas que compilaram o compilador na Fase 0, ao lado do que o README do Rattle pede. Uma ficou abaixo, com um terço dos núcleos e menos da metade da memória, e as duas chegaram ao mesmo compilador, byte a byte.
- **O que isto não é:** é um laboratório, sem promessa de estabilidade nem de segurança, e não é para produção. Nenhum especialista em infraestrutura, DevOps ou segurança o revisou, então ninguém deve usá-lo em produção sem isso. As provas cobrem o que os contratos dizem, e não o projeto inteiro.
- **As conclusões do mantenedor,** com as suas próprias palavras e assinadas, ficam no artigo. O assistente só aponta erros de digitação e as traduz.
- **Um artigo, em `docs/poc-article.md`:** a história do projeto, para desenvolvedores e para quem tiver curiosidade. O mantenedor o escreve em inglês, e o assistente ajuda a atualizar e a revisar. As traduções para o português e o espanhol só vêm depois que o mantenedor aprova o texto em inglês, no mesmo pull request, que fica aberto até os três estarem lá. Ele não passa por revisão por pares, e diz isso. Também diz como a IA foi usada. Os números vêm dos mesmos arquivos do relatório. A homenagem e os agradecimentos são escolha do mantenedor, que aprova cada palavra.

## O que as provas vão dizer e o que não vão

- **Provado:** os codecs decodificam o que codificam e nunca leem fora dos limites, um CRC errado é sempre recusado, todo evento enviado ao PostgreSQL está dentro dos limites, e a sessão nunca envia `COMMIT` antes do update do offset da mesma transação.
- **Assumido:** que o Kafka e o PostgreSQL se comportam como está na documentação, os modelos do Linux e do x86, o AnTT e o front-end do Rattle. Então, "exatamente uma vez" é uma prova sobre o que enviamos, mais um teste de queda.
