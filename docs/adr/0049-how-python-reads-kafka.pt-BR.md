# 49. Como o consumer em Python lê o Kafka

[English](0049-how-python-reads-kafka.md) · **Português (Brasil)** · [Español (Latinoamérica)](0049-how-python-reads-kafka.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Python usa o `confluent-kafka`, feito com a `librdkafka`, um cliente em C. Ela se conecta, pede e tenta de novo sozinha. A documentação dela e um Kafka 4.4.0 real mostram onde ela não faz o que as nossas decisões dizem:

| O que acontece | O que a `librdkafka` faz |
|---|---|
| Uma transação foi cancelada | Por padrão, esconde os records, e a [decisão 27](0027-records-of-aborted-transactions-come-too.pt-BR.md) os entrega |
| O offset não está no log | Por padrão, vai para o fim do log |
| O tópico não existe | Só diz isso depois de 30 segundos |
| O Kafka para e volta | Uma vez, nunca mais leu: 28 segundos depois de o Kafka parar, com ele já de volta e um record à espera, um cliente novo tomou o lugar dela |
| O Kafka está fora do ar | Dá o mesmo erro dezenas de vezes em um segundo |
| Qualquer coisa a dizer | Escreve na saída de erro, em um formato próprio |

## Opções

- **Confiar nos padrões.** Records seriam perdidos em silêncio.
- **Configurar o que dá e vigiar o resto.**

## Decisão

**A configuração** diz tudo: ler tudo, parar em um offset que não existe, conferir o CRC, não salvar nada no Kafka e não ter log próprio. As esperas são as das decisões 19 e 21.

**Uma leitura que fica parada.** Depois de 30 segundos sem nada, o consumer pergunta ao Kafka, por outra conexão, onde o log termina. Se há records, ele troca o cliente por um novo, no mesmo offset, e avisa. O tempo é maior que os 5 segundos em que o Kafka pode segurar uma leitura, para não recomeçar sem fim.

**O tópico** é procurado na primeira leitura que não traz nada, e os 60 segundos da [decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) contam a partir daí.

**Os erros** são os da decisão 21. Cada tipo que passa vai para o log uma vez em uma queda, e de novo depois de 30 segundos.

**Uma pergunta que perde o broker** também passa. Se o Kafka é morto enquanto o consumer pergunta onde o log termina, a `librdkafka` pode dar `_DESTROY_BROKER`: ela abandonou o broker, com a pergunta em andamento. Depois de uma conexão que cai, ela pergunta de novo sozinha, e depois deste erro não. Então o consumer avisa no log, continua lendo e pergunta de novo depois de, no máximo, mais 30 segundos sem nada novo. Isso contorna um comportamento da biblioteca, e não o corrige ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)).

**Um offset que volta para trás** faz o consumer parar. O Kafka nunca faz isso.

## Consequências

- Depois de uma queda do Kafka, até 30 segundos a mais podem passar antes de o consumer ler de novo. Nada se perde nesse meio-tempo.
- O próximo offset pode ser diferente do de outro cliente onde há marcas de transações, que só alguns clientes contam. O tópico da comparação não tem nenhuma.
- Um sinal espera a leitura em andamento: cerca de 1 segundo, ou até 2 enquanto o consumer pergunta algo.
- A leitura que ficou parada parece ser o defeito da `librdkafka` que a [decisão 11](0011-confluent-kafka-for-the-producer.pt-BR.md) encontrou no producer: ela esquece o único broker e nunca mais se conecta. Foi vista uma vez aqui, e a causa não foi procurada.
- Se o log termina com a marca de uma transação, o consumer reabre a leitura e repete o aviso a cada 30 segundos, sem fim: a marca conta no fim do log, e nunca vem como um record. Nada se perde, e o nosso producer não usa transações.
- Não testado: uma cota e um CRC errado. Pela configuração, um CRC errado faz o consumer parar.
