# Decisões

[English](README.md) · **Português (Brasil)** · [Español (Latinoamérica)](README.es-419.md)

Um ADR (registro de decisão de arquitetura) é uma nota curta sobre uma decisão: o contexto, as opções, o que foi escolhido e quanto custa. Uma decisão pode mudar. Nesse caso, a página antiga fica, diz qual a substituiu, e a nova recebe o próximo número.

| | Decisão |
|---|---|
| 1 | [Chamadas de sistema diretas e codecs puros](0001-raw-system-calls-and-pure-codecs.pt-BR.md) |
| 2 | [Uma API flexível do Kafka e três simples](0002-kafka-api-versions.pt-BR.md) |
| 3 | [SCRAM-SHA-256, escrito em Rattle](0003-scram-written-in-rattle.pt-BR.md) |
| 4 | [O protocolo estendido, sem COPY](0004-extended-protocol-without-copy.pt-BR.md) |
| 5 | [O offset mora com os dados](0005-the-offset-lives-with-the-data.pt-BR.md) |
| 6 | [Um evento pode trocar de ID](0006-an-event-may-change-its-id.pt-BR.md) |
| 7 | [Tools de MCP escolhidas, e nada de SQL livre](0007-chosen-mcp-tools-and-no-free-sql.pt-BR.md) |
| 8 | [As provas rodam fora do GitHub](0008-proofs-run-outside-github.pt-BR.md) |
| 9 | [Um site feito dos textos, onde eles estão](0009-a-site-made-from-the-texts-where-they-are.pt-BR.md) |
| 10 | [Alembic, com SQL puro](0010-alembic-with-plain-sql.pt-BR.md) |
| 11 | [confluent-kafka para o producer](0011-confluent-kafka-for-the-producer.pt-BR.md) |
| 12 | [Uma mensagem binária nossa](0012-a-binary-message-of-our-own.pt-BR.md) |
| 13 | [Dois feeds: o do dia e o da semana](0013-two-feeds-the-day-and-the-week.pt-BR.md) |
| 14 | [Um leitor que diz por quê, e varints que recusam bits a mais](0014-a-reader-that-says-why.pt-BR.md) |
| 15 | [O codec segue os leitores do próprio Kafka, e é testado com bytes de um broker real](0015-the-codec-follows-kafkas-readers.pt-BR.md) |
| 16 | [O codec lê todos os batches, e o cliente escolhe o que entregar](0016-the-codec-reads-all-the-client-chooses.pt-BR.md) |
| 17 | [A função diz até onde salvou](0017-the-function-says-how-far-it-saved.pt-BR.md) |
| 18 | [O cliente avisa o que acontece, e não escreve log](0018-the-client-reports-what-happens.pt-BR.md) |
| 19 | [Checkpoints que o próprio Kafka espera](0019-checkpoints-that-kafka-waits-for.pt-BR.md) |
| 20 | [Um limite para cada resposta, acima de qualquer batch válido](0020-a-limit-on-each-response.pt-BR.md) |
| 21 | [Quanto esperar, o que tentar de novo e quando parar](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) |
| 22 | [Onde o cliente conecta, e por onde começa](0022-where-the-client-connects-and-starts.pt-BR.md) |
| 23 | [O que o cliente confere nos records, e o que ele entrega](0023-what-the-client-checks-and-hands-over.pt-BR.md) |
| 24 | [Como os bytes de uma mensagem saem e chegam](0024-how-the-bytes-of-a-message-move.pt-BR.md) |
| 25 | [Como uma conexão abre, falha e fecha](0025-how-a-connection-opens-and-closes.pt-BR.md) |
| 26 | [O loop tenta de novo, conta o que acontece e termina](0026-the-loop-tries-again-tells-and-ends.pt-BR.md) |
| 27 | [Records de transações abortadas e abertas também vêm](0027-records-of-aborted-transactions-come-too.pt-BR.md) |
| 28 | [O COMMIT vai sozinho, depois de todas as respostas](0028-commit-goes-alone.pt-BR.md) |
| 29 | [Um comando por linha, enviados em grupos](0029-one-command-per-row-in-groups.pt-BR.md) |
| 30 | [Quais erros do PostgreSQL passam sozinhos](0030-which-errors-of-postgresql-pass.pt-BR.md) |
| 31 | [Uma biblioteca só para o socket dos dois clientes](0031-one-library-for-the-socket.pt-BR.md) |
| 32 | [Sem senha nos testes, até o SCRAM](0032-no-password-in-the-tests-until-scram.pt-BR.md) |
| 33 | [Uma mensagem que não conhecemos para o cliente](0033-a-message-we-do-not-know-stops-the-client.pt-BR.md) |
| 34 | [Só o nosso COMMIT termina a transação](0034-only-our-commit-ends-the-transaction.pt-BR.md) |
| 35 | [Um sinal não interrompe a transação, e uma pergunta é um SELECT](0035-a-signal-does-not-stop-a-save.pt-BR.md) |
| 36 | [Com senha, só um servidor que assina](0036-only-a-server-that-signs.pt-BR.md) |
| 37 | [Um limite para as iterações, e a chave feita uma vez](0037-a-limit-on-the-iterations.pt-BR.md) |
| 38 | [O Linux dá o número aleatório de cada login](0038-linux-gives-the-random-number.pt-BR.md) |
| 39 | [O que é recusado, e o que para o consumer](0039-what-is-refused-and-what-stops.pt-BR.md) |
| 40 | [Uma resposta grande é salva em partes](0040-a-large-response-is-saved-in-parts.pt-BR.md) |
| 41 | [O consumer reconhece o log onde parou](0041-the-consumer-recognizes-the-log.pt-BR.md) |
| 42 | [Depois de "não se sabe", o offset é lido primeiro](0042-after-not-known-read-the-offset.pt-BR.md) |
| 43 | [Um ID antigo sempre aponta para o atual](0043-an-old-id-points-to-the-current-one.pt-BR.md) |
| 44 | [Quando o Docker inicia o consumer de novo](0044-when-docker-starts-it-again.pt-BR.md) |
| 45 | [Um evento, uma linha, e uma linha pode se perder](0045-one-line-that-may-be-lost.pt-BR.md) |
| 46 | [O primeiro defeito dá o motivo](0046-the-first-defect-gives-the-reason.pt-BR.md) |
| 47 | [Uma linha que já existe leva o consumer ao offset](0047-a-row-that-is-already-there.pt-BR.md) |
| 48 | [Como o consumer em Python vê o tempo e os erros](0048-how-python-sees-time-and-errors.pt-BR.md) |
| 49 | [Como o consumer em Python lê o Kafka](0049-how-python-reads-kafka.pt-BR.md) |
| 50 | [A prova é contra o jeito de escrever a mensagem](0050-the-proof-is-against-how-a-message-is-written.pt-BR.md) |
| 51 | [Como o consumer em Go vê o PostgreSQL](0051-how-go-sees-postgresql.pt-BR.md) |
| 52 | [Sem nenhum broker e sem erro, o cliente tenta de novo](0052-no-broker-and-no-error.pt-BR.md) |
| 53 | [Como o consumer em Go lê o Kafka](0053-how-go-reads-kafka.pt-BR.md) |
| 54 | [Cada defeito é definido sozinho](0054-each-defect-is-defined-alone.pt-BR.md) |
| 55 | [O cliente pede para não ler tabelas inteiras, ao entrar](0055-the-client-asks-not-to-read-whole-tables.pt-BR.md) |
| 56 | [A prova diz quais comandos uma parte tem, e as tabelas testam o SQL](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md) |
| 57 | [O banco e o cliente do Kafka têm dois offsets](0057-the-database-and-the-client-have-two-offsets.pt-BR.md) |
| 58 | [Um só comando para a regra dos IDs](0058-one-command-for-the-rule-of-the-ids.pt-BR.md) |
| 59 | [Os 8 segundos são da tentativa inteira](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) |
| 60 | [Os dois offsets de uma linha se seguem](0060-the-two-offsets-follow-each-other.pt-BR.md) |
| 61 | [O que o programa leva para a próxima parte](0061-what-the-program-carries-to-the-next-part.pt-BR.md) |
| 62 | [Planos gerais para os consumers, para a comparação](0062-general-plans-for-the-consumers.pt-BR.md) |
| 63 | [Uma imagem com o compilador, para repetir as provas](0063-an-image-with-the-compiler.pt-BR.md) |
| 64 | [O PostgreSQL escreve a resposta](0064-postgresql-writes-the-answer.pt-BR.md) |
| 65 | [Cada servidor confere os valores, e os decimais são textos](0065-each-server-checks-the-values.pt-BR.md) |
| 66 | [Uma pergunta é repetida uma vez](0066-a-question-is-repeated-once.pt-BR.md) |
| 67 | [Uma conexão tem várias perguntas, escolhidas pelo nome](0067-many-questions-by-their-names.pt-BR.md) |
| 68 | [O Rattle lê JSON sem limite de profundidade](0068-json-has-no-limit-of-depth.pt-BR.md) |
| 69 | [O JSON é escrito a partir de valores sempre bons](0069-json-is-written-from-values.pt-BR.md) |
| 70 | [Qual erro do MCP vem primeiro, em Rattle](0070-which-error-comes-first.pt-BR.md) |
| 71 | [As respostas do MCP são especificadas pelo que quem lê encontra](0071-an-answer-is-what-a-reader-finds.pt-BR.md) |
| 72 | [Quando o servidor MCP em Rattle sai](0072-when-the-mcp-server-in-rattle-leaves.pt-BR.md) |
| 73 | [Nada que roda muda na Fase 7](0073-nothing-that-runs-changes.pt-BR.md) |
