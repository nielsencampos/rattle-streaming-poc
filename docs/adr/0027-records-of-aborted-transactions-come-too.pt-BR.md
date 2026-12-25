# 27. Records de transações abortadas e abertas também vêm

[English](0027-records-of-aborted-transactions-come-too.md) · **Português (Brasil)** · [Español (Latinoamérica)](0027-records-of-aborted-transactions-come-too.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Um producer pode escrever no Kafka em uma transação, e depois confirmá-la ou abortá-la. Os records vão para o log na hora, nos dois casos. O que vem depois deles é um batch de controle, que diz como ela terminou. Cada Fetch diz o que o leitor quer: o nível de isolamento 0, `READ_UNCOMMITTED`, é tudo; o nível 1, `READ_COMMITTED`, para antes da primeira transação aberta, e traz a lista das abortadas, para o leitor pular.

O nosso cliente pede com o nível 0. Isso só estava no código e no diário da Fase 2, e nenhuma decisão dizia o que significa para quem usa o cliente.

## Opções

- **Nível 0:** entregar todos os records, e dizer isso.
- **Nível 1:** entregar só os records confirmados. Muda o pedido, quais records o cliente escolhe e as provas disso.

## Decisão

**O nível 0 fica.** O producer deste projeto não usa transações, então para ele os dois são iguais.

- Os records de uma transação **abortada** são entregues, como qualquer outro.
- Os de uma transação ainda **aberta** também. Ela pode ser abortada depois, e nada vai avisar a função.
- Os batches de controle continuam escondidos ([decisão 23](0023-what-the-client-checks-and-hands-over.pt-BR.md)). Então a função não tem como saber quais records estavam em uma transação.

O texto de `run`, no código, também diz isso, para quem usa o cliente e não lê as decisões.

## Consequências

- Quem precisa só de records confirmados não pode usar este cliente em um tópico com transações.
- Um Kafka 4.4.0 real mostrou isso: de três transações com três records cada, uma confirmada, uma abortada e uma aberta, vieram os nove records. Um leitor com o nível 1 recebeu três.
- O `librdkafka` e o consumidor em Java aceitam qualquer um dos dois níveis, então o mesmo tópico pode parecer diferente para eles.
