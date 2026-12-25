# 30. Quais erros do PostgreSQL passam sozinhos

[English](0030-which-errors-of-postgresql-pass.md) · **Português (Brasil)** · [Español (Latinoamérica)](0030-which-errors-of-postgresql-pass.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O PostgreSQL dá a cada erro um código de 5 caracteres, o SQLSTATE. Os dois primeiros são a classe dele. Alguns erros passam se o programa espera, e outros voltam para sempre. Quem usa a biblioteca precisa saber qual é qual.

## Opções

- **Tentar tudo de novo.** Uma senha errada ou um SQL quebrado seriam tentados para sempre, em silêncio.
- **Nunca tentar de novo.** Cada reinício do PostgreSQL pararia o consumer.
- **Uma lista dos erros que passam.** Qualquer outro para.

## Decisão

Uma lista. Uma conexão perdida segue a [decisão 24](0024-how-the-bytes-of-a-message-move.pt-BR.md), como no cliente Kafka. Um erro do PostgreSQL passa se está aqui:

| SQLSTATE | O que é |
|---|---|
| `57P01`, `57P02`, `57P03` | O servidor está parando, caiu ou está iniciando |
| `53` | A classe dos recursos que faltam, como conexões demais ou disco cheio |
| `40` | A classe de uma transação que perdeu para outra, como em um deadlock |
| `55P03`, `57014`, `25P03` | Um bloqueio ou um comando que demorou demais, ou uma transação que ficou parada |
| Qualquer outro | Para: senha, banco que não existe, SQL, permissão, dado que o PostgreSQL recusa ou erro de protocolo |

A biblioteca diz qual foi o tipo, com o código e a mensagem do PostgreSQL. Ela não tenta de novo sozinha: a função do consumer responde `TryAgain`, e o cliente Kafka já espera cada vez mais.

## Consequências

- O servidor real mostrou `57P01`, `57P03`, `53300`, `57014` e `25P03` e, entre os que param, `22021`, `22P03`, `23502`, `28000`, `3D000`, `42P01` e `08P01`. Os outros da lista vêm da documentação dele.
- Um disco cheio é tentado de novo até alguém liberar espaço. Cada tentativa é informada.
- Um tipo novo de erro para um consumer saudável. É intencional: ele aparece, e a lista pode crescer.
- A mensagem do PostgreSQL pode ter valores da linha. Aqui eles são dados públicos.
