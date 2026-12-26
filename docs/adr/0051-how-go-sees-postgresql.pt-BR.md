# 51. Como o consumer em Go vê o PostgreSQL

[English](0051-how-go-sees-postgresql.md) · **Português (Brasil)** · [Español (Latinoamérica)](0051-how-go-sees-postgresql.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Go usa o `pgx` 5.14.0, um cliente escrito em Go, sem a libpq. O código dele e um PostgreSQL 19 real mostram onde ele não faz o que as nossas decisões dizem:

| O que acontece | O que o `pgx` faz |
|---|---|
| O servidor recusa a conexão | Dá o código do PostgreSQL, também para uma senha errada |
| O servidor não pede senha, ou não manda a assinatura | Entra, exceto se for avisado para não entrar |
| O servidor diz quantas iterações o SCRAM tem | Aceita até 10.000.000, sem mínimo. Isso é fixo no código dele |
| O tempo acaba enquanto o `COMMIT` espera | Pede ao PostgreSQL que cancele, por outra conexão. O PostgreSQL para de esperar, e **a transação fica salva** |
| O contexto de uma chamada é cancelado | Para na hora, também no meio de uma transação |
| O mesmo comando vem de novo | O PostgreSQL guarda o plano dele. Um plano feito com a tabela vazia lê a tabela inteira a cada vez, mesmo depois que ela cresce |

O caso do `COMMIT` que espera foi visto com um `COMMIT` que esperava um servidor de reserva que não existe: uma vez com um programa descartável, e depois em cada execução do teste que o repete, mais de 25.

## Opções

- **Para o cliente:** o `pgx`; o `lib/pq`, pela interface da biblioteca padrão; ou um cliente nosso, como em Rattle.
- **Para as iterações:** mudar o código do `pgx` ou aceitar o limite dele.
- **Para o sinal:** um contexto para tudo, ou um para o que pode parar e outro para a transação.
- **Para os planos:** um plano novo para cada comando, ou uma sessão que nunca lê uma tabela inteira se houver um índice.

## Decisão

**O `pgx`, com `require_auth=scram-sha-256`.** Um servidor que não assina é recusado ([decisão 36](0036-only-a-server-that-signs.pt-BR.md)). Com um código, a lista da [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md) decide, e nenhum texto de erro é lido. Sem código, só passam as conexões perdidas das decisões [24](0024-how-the-bytes-of-a-message-move.pt-BR.md) e [25](0025-how-a-connection-opens-and-closes.pt-BR.md) e o fim do tempo.

**O limite de iterações é o do `pgx`.** O da [decisão 37](0037-a-limit-on-the-iterations.pt-BR.md), de 4.096 a 100.000, é só do cliente que escrevemos.

**Dois contextos.** O sinal cancela o que abre a conexão e lê o offset, também depois de "não se sabe". A transação tem outro, que só o tempo encerra ([decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md)). Os dois têm o mesmo limite de 8 segundos, desde o começo da tentativa.

**Todo problema do `COMMIT` é "não se sabe",** menos uma resposta de gravidade `ERROR` ou `ROLLBACK`. A próxima tentativa lê o offset antes ([decisão 42](0042-after-not-known-read-the-offset.pt-BR.md)).

**Sempre por um índice.** A sessão tem o `enable_seqscan` desligado, e a regra dos IDs procura as linhas por vetores, e não por junções. Isso só muda o caminho, e não o resultado. O tempo de cada 1.000 eventos, até 8.000, em uma execução de cada:

| Como | Os primeiros | Os últimos |
|---|---|---|
| Com junções, como foi escrito primeiro | 0,25 s | 1,92 s |
| Com vetores, e um plano novo para cada comando | 0,74 s | 0,48 s |
| Com vetores, e `enable_seqscan` desligado | 0,18 s | 0,17 s |

**Um índice também pode ser o errado.** Isso não bastou. A regra dos IDs tinha `AND superseded_by IS NOT NULL`, e com uma tabela pequena que acabou de passar pelo `ANALYZE`, o PostgreSQL usava o índice dos ponteiros para isso, e lia esse índice inteiro para cada evento. A sessão de planejamento mediu, depois que o consumer em Python teve o mesmo problema: 1.799.400 linhas para 6.000 eventos. A condição saiu. Um nulo na lista não encontra nada, então o resultado é o mesmo: as tabelas compartilhadas e o modelo dos IDs confirmam.

**O texto da regra agora é o do consumer em Rattle,** desde 26/12/2026, pela [decisão 58](0058-one-command-for-the-rule-of-the-ids.pt-BR.md): os três consumers usam o mesmo, para que a Fase 7 compare os programas, e não o SQL. O que estava aqui não tinha defeito. O `pgx` aceita o novo sem nenhuma mudança, e o `enable_seqscan` continua desligado. A tabela acima foi medida com o texto de antes.

## Consequências

- O pedido de cancelamento não desfaz uma transação cujo `COMMIT` está esperando. O consumer não conta com ele: lê o offset, como depois de qualquer outro "não se sabe".
- Nesse caso, o PostgreSQL desiste de esperar o servidor de reserva. O nosso não tem nenhum, então isso só importa se um for criado.
- Um servidor falso pode pedir 1 iteração, e depois testar senhas contra a prova no computador dele. Também pode pedir 10.000.000, e segurar o consumer além do limite de tempo: o cálculo não olha o relógio.
- **Sem saída de erros,** o Go abre `/dev/null` no lugar dela antes de o programa começar. Nada mais recebe o número 2, como pede a [decisão 45](0045-one-line-that-may-be-lost.pt-BR.md), mas as linhas não vão a lugar nenhum e contam como escritas.
- Um teste conta as linhas que o PostgreSQL lê, com cada índice e sem nenhum, a partir de uma tabela nova, de uma vazia depois do `VACUUM` e de tabelas com 1 e com 6 linhas depois do `ANALYZE`. Com a condição de volta, 2.000 eventos leem 1.005.000 linhas pelos ponteiros, e ele falha.
- Um teste compara o texto da regra com o do código em Rattle, sem contar os espaços e os tipos.
- Os testes precisam do Docker e também do `uv`, porque as tabelas vêm das migrations reais.
