# 48. Como o consumer em Python vê o tempo e os erros

[English](0048-how-python-sees-time-and-errors.md) · **Português (Brasil)** · [Español (Latinoamérica)](0048-how-python-sees-time-and-errors.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Python usa o `psycopg`, que usa a libpq, o cliente do próprio PostgreSQL. Um PostgreSQL 19 real mostrou duas diferenças em relação ao cliente em Rattle:

- **Nenhum código quando uma conexão não abre.** A libpq só dá um texto, tanto para uma senha errada quanto para um servidor que está iniciando. A [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md) precisa do código.
- **Nenhum limite de tempo para uma transação inteira.** O `transaction_timeout`, no servidor, termina a transação com `25P04`, que não está na lista da decisão 30. Ele também não faz nada se o servidor ou a rede ficar em silêncio.

**Os planos dos comandos** entraram em 26/12/2026. O `psycopg` prepara um comando que se repete, e então o PostgreSQL guarda o plano dele. Um plano feito para uma tabela pequena lê a tabela inteira a cada evento, também depois que ela cresce.

## Opções

- **Para os erros:** pedir o código de outro jeito, tentar tudo de novo ou ler o texto.
- **Para o tempo:** o limite do servidor, um limite para cada espera ou um timer no cliente que derruba a conexão.
- **Para os planos:** um plano novo para cada comando, ou uma sessão e um comando que sempre vão por um índice.

## Decisão

**O texto, só quando não há código.** Se o servidor recusou a conexão (`FATAL`), isso só passa com os textos de um servidor que inicia, que para ou que não tem mais conexões. Qualquer outra recusa para o consumer. Se a própria libpq diz que o servidor não provou que conhece a senha, o consumer para ([decisão 36](0036-only-a-server-that-signs.pt-BR.md)). O que sobra é uma conexão que caiu ou que nunca abriu, e isso passa.

**Um timer de 8 segundos** para cada parte, com o `COMMIT`. No fim dele, o timer derruba a conexão, e o consumer vê uma conexão perdida. Isso fica abaixo dos 10 segundos que o `docker stop` dá.

**O erro no log só tem a mensagem principal do PostgreSQL,** e não o detalhe, que tem a linha inteira.

**Por um índice, e pelo certo.** A sessão tem o `enable_seqscan` desligado, e a regra dos IDs ([decisão 43](0043-an-old-id-points-to-the-current-one.pt-BR.md)) acha as suas linhas por arrays, e não por `JOIN`. Cada um sozinho não basta: com o `JOIN`, o PostgreSQL lê o índice inteiro no lugar da tabela inteira. Isso muda só o caminho, e não o resultado.

Esta decisão dizia que, assim, era sempre por um índice bom, e isso estava errado. Com arrays, o comando daquele momento ainda podia percorrer um índice inteiro, se o plano fosse feito com quase nenhuma linha na tabela. A [decisão 58](0058-one-command-for-the-rule-of-the-ids.pt-BR.md) muda o comando.

**Nenhuma variável do próprio PostgreSQL,** como [no de Go](0053-how-go-reads-kafka.pt-BR.md). O programa tira do seu ambiente toda variável que começa com `PG`: a `libpq` obedeceria a elas, e com `PGHOSTADDR` ela iria a outro endereço. Isso foi acrescentado em 27/12/2026.

## Consequências

- Um teste conta as linhas lidas, por um índice ou não, a partir de uma tabela nova, de uma vazia e de uma pequena: cerca de 3 para cada evento. Ele falha se qualquer parte desta decisão sair.
- Os textos estão em inglês porque a nossa imagem está. Em outro idioma, um servidor que inicia pararia o consumer, o que aparece.
- Uma gravação lenta é "não se sabe", e nunca "não foi salvo". A decisão 42 já cobre isso.
- Testado com um PostgreSQL real: uma senha errada, nenhuma conexão livre, uma tabela que alguém segura e uma conexão que o administrador encerra. Testado com um servidor falso: nenhuma pergunta sobre a senha e uma assinatura errada.
- PostgreSQL parado e morto com o programa trabalhando: ele sempre continuou sozinho. No único log lido, o servidor cortou a conexão, recusou ou deu `57P01`. Os textos de um servidor que inicia ou para não apareceram, então continuam sem teste.
