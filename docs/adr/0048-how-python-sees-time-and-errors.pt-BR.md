# 48. Como o consumer em Python vê o tempo e os erros

[English](0048-how-python-sees-time-and-errors.md) · **Português (Brasil)** · [Español (Latinoamérica)](0048-how-python-sees-time-and-errors.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Python usa o `psycopg`, que usa a libpq, o cliente do próprio PostgreSQL. Um PostgreSQL 19 real mostrou duas diferenças em relação ao cliente em Rattle:

- **Nenhum código quando uma conexão não abre.** A libpq só dá um texto, tanto para uma senha errada quanto para um servidor que está iniciando. A [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md) precisa do código.
- **Nenhum limite de tempo para uma transação inteira.** O `transaction_timeout`, no servidor, termina a transação com `25P04`, que não está na lista da decisão 30. Ele também não faz nada se o servidor ou a rede ficar em silêncio.

## Opções

- **Para os erros:** pedir o código de outro jeito, tentar tudo de novo ou ler o texto.
- **Para o tempo:** o limite do servidor, um limite para cada espera ou um timer no cliente que derruba a conexão.

## Decisão

**O texto, só quando não há código.** Se o servidor recusou a conexão (`FATAL`), isso só passa com os textos de um servidor que inicia, que para ou que não tem mais conexões. Qualquer outra recusa para o consumer. Se a própria libpq diz que o servidor não provou que conhece a senha, o consumer para ([decisão 36](0036-only-a-server-that-signs.pt-BR.md)). O que sobra é uma conexão que caiu ou que nunca abriu, e isso passa.

**Um timer de 8 segundos** para cada parte, com o `COMMIT`. No fim dele, o timer derruba a conexão, e o consumer vê uma conexão perdida. Isso fica abaixo dos 10 segundos que o `docker stop` dá.

**O erro no log só tem a mensagem principal do PostgreSQL,** e não o detalhe, que tem a linha inteira.

## Consequências

- Os textos estão em inglês porque a nossa imagem está. Em outro idioma, um servidor que inicia pararia o consumer, o que aparece.
- Uma gravação lenta é "não se sabe", e nunca "não foi salvo". A decisão 42 já cobre isso.
- Testado com um PostgreSQL real: uma senha errada, nenhuma conexão livre, uma tabela que alguém segura e uma conexão que o administrador encerra. Testado com um servidor falso: nenhuma pergunta sobre a senha e uma assinatura errada.
- PostgreSQL parado e morto com o programa trabalhando: ele sempre continuou sozinho. No único log lido, o servidor cortou a conexão, recusou ou deu `57P01`. Os textos de um servidor que inicia ou para não apareceram, então continuam sem teste.
