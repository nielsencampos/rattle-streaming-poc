# 47. Uma linha que já existe leva o consumer ao offset

[English](0047-a-row-that-is-already-there.md) · **Português (Brasil)** · [Español (Latinoamérica)](0047-a-row-that-is-already-there.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 42](0042-after-not-known-read-the-offset.pt-BR.md) tem um caso que passa sozinho: o primeiro `COMMIT` ainda espera, a conexão nova lê o offset antigo e tenta a mesma parte de novo. A decisão conta com o comando do offset mudando 0 linhas.

Mas esse comando é o último da parte. Um PostgreSQL 19 real, com um `COMMIT` que esperava por um servidor de reserva que não existe, respondeu isto à segunda tentativa, uma vez para cada caso:

| O que a parte tem | Um `INSERT` simples | Com `ON CONFLICT DO NOTHING` |
|---|---|---|
| Um record recusado | Erro `23505`, em `rejected_events` | 0 linhas, e depois 0 linhas no offset |
| O primeiro offset de todos | Erro `23505`, em `consumer_offsets` | 0 linhas |

Pela [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md), o `23505` para o consumer. Pela [decisão 44](0044-when-docker-starts-it-again.pt-BR.md), o Docker não o inicia de novo. Então um reinício em um mau momento pararia o serviço, sem nada errado nos dados.

## Opções

- **Pôr o `23505` entre os erros que passam.** Isso também esconderia um defeito de verdade, tentado de novo sem fim.
- **O comando do offset primeiro.** Ele descobriria antes dos outros. Mas a regra que vai ser provada em Rattle tem o offset como último comando ([decisão 40](0040-a-large-response-is-saved-in-parts.pt-BR.md)).
- **`ON CONFLICT DO NOTHING`,** e contar as linhas.

## Decisão

Os dois `INSERT`, o de uma recusa e o do primeiro offset, têm `ON CONFLICT DO NOTHING`. O de `rejected_events` não diz em quais colunas: para dizer, o usuário do consumer precisaria ler a tabela, e ele só pode escrever.

**0 linhas, em uma recusa ou no offset, desfazem a parte.** A função então lê o offset em uma conexão nova, como na decisão 42, e faz o que a tabela dela diz, com uma diferença: se uma recusa já existia e o offset ainda é o de antes da parte, o consumer para com um erro.

Esse último caso não é um `COMMIT` que espera. O PostgreSQL só responde 0 linhas depois que a outra transação terminou, e o offset mudou com ela. Então a recusa veio de outro log com o mesmo nome, ou alguém mudou o offset à mão ([decisão 41](0041-the-consumer-recognizes-the-log.pt-BR.md)).

## Consequências

- Isto corrige a decisão 41, que contava com o erro `23505` para parar o consumer. Ele ainda para, agora com um erro próprio.
- O número de linhas de cada recusa tem de ser lido, e não só o do offset. Sem isso, uma recusa poderia desaparecer em silêncio.
- Vale para os três consumers, já que o SQL é o mesmo.
- A tabela acima veio de programas descartáveis, só com as duas tabelas do caso. Os testes do consumer repetem os dois casos com as reais, e também a recusa de outro log.
