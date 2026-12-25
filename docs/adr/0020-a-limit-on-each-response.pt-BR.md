# 20. Um limite para cada resposta, acima de qualquer batch válido

[English](0020-a-limit-on-each-response.md) · **Português (Brasil)** · [Español (Latinoamérica)](0020-a-limit-on-each-response.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Uma resposta começa com o seu tamanho, em 4 bytes. Se o cliente acreditasse nele, um número errado poderia pedir 2 GiB. Mas um limite baixo demais também é uma armadilha: o Kafka manda o primeiro batch inteiro, mesmo acima dos limites do pedido. Um Kafka 4.4.0 real mandou um batch de 2,5 MB para um pedido com limites de 1.000 bytes. Um cliente que o recusasse pararia para sempre naquele offset.

## Opções

- **Usar o `max_bytes` do pedido como limite.** Está errado, como se vê acima.
- **Nenhum limite.**
- **Um limite acima do maior batch que um producer consegue mandar.**

## Decisão

O limite é uma configuração que quem usa tem de escrever, sem um padrão no cliente. Recomendamos 100 MiB e 1 KiB, 104.858.624 bytes. Por padrão, o Kafka aceita pedidos de no máximo 100 MiB (`socket.request.max.bytes`), então nenhum batch de um producer é maior. O 1 KiB é para o que vem em volta dos records. Por padrão, um batch só pode ter cerca de 1 MiB (`max.message.bytes`), mas cada tópico pode mudar isso.

O tamanho é conferido antes de reservar qualquer memória. Acima do limite, ou negativo, o cliente para com um erro que tem os dois números. Ele não tenta de novo, porque viria a mesma resposta.

Abaixo do limite, a memória cresce conforme os bytes chegam, e não pelo tamanho declarado.

O cliente recusa um limite que não esteja pelo menos 1 KiB acima de `partition_max_bytes`.

## Consequências

- Um broker com o `socket.request.max.bytes` aumentado pode precisar de um limite maior aqui também. O erro diz qual tamanho veio.
- O decoder copia os records, então o cliente usa mais memória que o tamanho de uma resposta.
- Que o tamanho é conferido antes, dá para provar. Quanta memória é reservada é só teste e leitura do código, como na [decisão 15](0015-the-codec-follows-kafkas-readers.pt-BR.md).
