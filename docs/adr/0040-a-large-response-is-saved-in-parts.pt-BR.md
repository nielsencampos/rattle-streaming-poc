# 40. Uma resposta grande é salva em partes

[English](0040-a-large-response-is-saved-in-parts.md) · **Português (Brasil)** · [Español (Latinoamérica)](0040-a-large-response-is-saved-in-parts.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O `save` não ouve sinais, então o limite de tempo dele tem de ficar abaixo dos 10 segundos do `docker stop` ([decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md)). Uma resposta do Kafka pode ter 4 MiB ([decisão 19](0019-checkpoints-that-kafka-waits-for.pt-BR.md)), o que dá uns 30.000 eventos, pela nossa estimativa.

Em um contêiner com 4 núcleos, um cliente em Python salvou eventos em um PostgreSQL 19 real, com três comandos para cada um e uma transação só. Rodou uma vez:

| Eventos | Tempo |
|---|---|
| 250 | 0,11 s |
| 2.500 | 0,86 s |
| 10.000 | 10,02 s |

Uma parte disso era um índice que faltava ([decisão 43](0043-an-old-id-points-to-the-current-one.pt-BR.md)). Mas qualquer limite de tempo tem um lote que não cabe nele. Esse lote estouraria o tempo, seria tentado inteiro de novo, e nunca seria salvo.

## Opções

- **Pedir menos ao Kafka.** Simples, mas um primeiro lote maior vem inteiro mesmo assim.
- **Um limite maior**, e um tempo maior para o `docker stop`. Só muda o problema de lugar.
- **Salvar a resposta em partes.**

## Decisão

A função salva os records em ordem, em transações de no máximo 1.000 records. Cada uma tem os seus eventos, as suas recusas e o offset depois deles, e pede o offset que a anterior deixou.

Entre duas partes, a função olha o sinal, sem esperar. Se um chegou, ela responde `TryAgain`, com `saved_to` no primeiro record que não está salvo, e o cliente sai na hora ([decisão 26](0026-the-loop-tries-again-tells-and-ends.pt-BR.md)). Ela dá a mesma resposta se uma parte falha com um erro que passa, e assim o que já foi salvo não é refeito.

Cada `save` tem um limite de 8 segundos. Com o segundo da despedida, ainda fica abaixo de 10.

## Consequências

- Com o índice, 1.000 eventos levaram de 0,21 a 0,26 s no mesmo contêiner. O programa em Rattle foi medido depois, no [diário da Fase 5](../journal/phase-5.pt-BR.md).
- Uma resposta deixa de ser tudo ou nada. Cada parte é, e é isso que a [decisão 5](0005-the-offset-lives-with-the-data.pt-BR.md) pede.
- Mais transações custam mais escritas no disco. Com uns 250 eventos por dia, isso não muda nada. A comparação da Fase 7 usa o mesmo limite de 1.000 registros por parte nos três consumers.
- A provar: que cada record de uma parte está nos comandos dela, salvo ou recusado, e que o último comando é o offset, com exatamente 1 linha.
- A [decisão 59](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) corrige o limite: os 8 segundos são da tentativa inteira, com a conexão nova e a leitura do offset, e não só do `save`.
