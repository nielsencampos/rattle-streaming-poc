# 39. O que é recusado, e o que para o consumer

[English](0039-what-is-refused-and-what-stops.md) · **Português (Brasil)** · [Español (Latinoamérica)](0039-what-is-refused-and-what-stops.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O validador pode recusar um evento, e [o formato da mensagem](../message-format.pt-BR.md) diz quais bytes um decodificador recusa. Nada dizia quais deles vão para `rejected_events` e quais param o consumer. A diferença importa: o que para o consumer para de novo a cada início, e o que o PostgreSQL recusa também para, pela [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md).

Um PostgreSQL 19 real respondeu, uma vez para cada caso, o que faz com valores que a mensagem permite:

| Valor | Resposta |
|---|---|
| Um ID de 2.600 bytes aleatórios | Salvo |
| Um ID de 2.800 bytes aleatórios | Erro `54000`: não cabe no índice |
| O maior horário de 64 bits | Erro `22008`: fora do intervalo |

A mensagem também pode vir sem profundidade, e a coluna não aceita isso. E um record pode vir do Kafka sem horário, enquanto `published_at` não pode ser nulo ([decisão 23](0023-what-the-client-checks-and-hands-over.pt-BR.md)).

## Opções

- **Parar em qualquer coisa estranha.** Uma mensagem ruim segura todas as outras.
- **Recusar tudo que é estranho, e seguir.** Com uma versão nova da mensagem, todos os eventos seriam recusados até alguém olhar.
- **Parar só no que as próximas mensagens também vão ter.**
- **Para um record sem horário:** o horário do consumer no lugar; uma coluna que pode ser nula; ou recusar.

## Decisão

**Uma versão desconhecida para o consumer.** É uma mensagem que um producer mais novo escreveu, e as outras serão como ela. O offset fica nessa mensagem, como diz a [decisão 17](0017-the-function-says-how-far-it-saved.pt-BR.md).

**O resto é recusado, com o motivo, e o consumer segue:**

- Uma mensagem sem nenhum byte, ou da versão 1 que o decodificador recusa.
- Um record sem valor, cujo `payload` é salvo sem nenhum byte.
- Uma chave que falta ou que não é o `event_id`.
- Um record sem horário.
- Um evento sem magnitude ou sem profundidade, ou com um número fora dos limites do [plano](../plan.pt-BR.md).
- Um `event_id` vazio ou com mais de 255 bytes.
- Um texto com o caractere zero, também entre os outros IDs.
- Um horário antes do ano 1 ou depois do ano 9999: o do evento, o da versão ou o do record.

O motivo é um de uma lista fixa de textos. Ele nunca tem uma parte da mensagem.

## Consequências

- Isto restringe a decisão 17, que falava de qualquer mensagem que não pode ser lida.
- A versão é só o primeiro byte. Então uma mensagem de bytes aleatórios, de outro programa, também pode parecer uma versão desconhecida e parar o consumer, até alguém olhar. Só o nosso producer escreve neste tópico.
- Nada desaparece: os bytes ficam em `rejected_events`, e cada recusa é uma linha do log.
- Um producer que escreve todas as mensagens erradas encheria `rejected_events`, e o consumer não pararia. O log e a tabela mostram isso.
- Um terremoto cujo record não tem horário não fica em `earthquakes`. O nosso producer sempre envia um, então seria um defeito para investigar.
- Os IDs da USGS vistos até agora têm uns 10 caracteres. O limite de 255 é nosso, e fica bem abaixo do que o índice aceita.
- A provar: só um evento dentro de todos esses limites vira um comando que escreve em `earthquakes`.
- A [decisão 46](0046-the-first-defect-gives-the-reason.pt-BR.md) tem a lista dos motivos, e diz qual vale quando há dois.
