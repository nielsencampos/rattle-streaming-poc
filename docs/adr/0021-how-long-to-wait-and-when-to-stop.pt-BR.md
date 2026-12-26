# 21. Quanto esperar, o que tentar de novo e quando parar

[English](0021-how-long-to-wait-and-when-to-stop.md) · **Português (Brasil)** · [Español (Latinoamérica)](0021-how-long-to-wait-and-when-to-stop.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O cliente tem de separar um problema que passa de um que não passa. O código do Kafka 4.4.0 tem duas respostas. Cada erro tem uma classe que diz se dá para tentar de novo, e o consumidor tem a sua própria lista, no `FetchCollector`. Elas não concordam: pela classe, uma mensagem corrompida pode ser pedida de novo, e o consumidor para nela.

Um Kafka 4.4.0 real mostrou o que acontece quando ele sai do ar. Parado normalmente, primeiro respondeu 6 ao Fetch e 5 no Metadata. Levou cerca de 3 segundos para voltar depois de um restart, e 12,5 depois de ser morto. Durante o restart, a porta do Docker aceitava conexões e as derrubava. Na rede do host, sem o proxy do Docker, elas foram recusadas até o Kafka voltar. Então uma conexão não quer dizer que o Kafka voltou.

## Opções

- **Seguir a classe de cada erro**, ou **seguir a lista do consumidor.**
- **Voltar a espera ao começo depois de uma conexão**, ou **só depois de uma resposta boa.**

## Decisão

**Os erros**, como o consumidor os trata, menos o 3 e os desconhecidos no ListOffsets, que ele tenta para sempre:

| O que fazer | Códigos de erro |
|---|---|
| Tentar de novo | 5, 6, 9, 56, 74, 75, 78 e -1 |
| Tentar de novo por até 60 segundos, e então parar | 3, o tópico ou a partição não existe |
| Parar | 1, 2, 17, 29, 35, 76 e qualquer outro |

**Uma resposta que chega inteira, mas errada**, para o cliente sem nova tentativa, porque viria a mesma resposta ou algo está quebrado. O erro diz qual foi o caso, e o offset, se já houver um:

- O `correlation_id` não é o do pedido.
- O decoder recusa os bytes: um CRC errado, um batch comprimido, bytes sobrando no fim.
- Há um batch cortado e nenhum inteiro.
- Um tópico ou uma partição que não foi pedida, ou uma que foi pedida e falta.

Uma resposta que para no meio, porque a conexão caiu ou o tempo acabou, é uma conexão perdida: o cliente tenta de novo.

**A exceção é uma cota.** Quando um cliente passa de uma, o Kafka responde ao Fetch sem erro, sem nenhum tópico e com um `throttle_time_ms` acima de 0. Quer dizer "espere e peça de novo". Só essa resposta exata é tentada de novo, como um erro do broker que passa. A espera é a maior entre a normal e o `throttle_time_ms`, até 30 segundos, porque o número vem da rede. Ela não conta como resposta boa. O evento dela diz que foi uma cota, o `throttle_time_ms` que veio e quanto o cliente vai esperar, para não parecer uma queda do Kafka.

**Os limites de tempo**, cada um para uma resposta inteira: 10 segundos para conectar e para cada pedido, e no Fetch 10 a mais que `max_wait_ms`, o que dá 15 com o valor recomendado.

**A espera antes de uma nova tentativa** é a mesma para uma conexão perdida, um limite de tempo e um erro do broker: 100 ms, depois o dobro a cada vez, até 5 segundos, sem desistir. Depois de qualquer um deles, o cliente conecta outra vez e recomeça do início, do mesmo offset. A espera só volta ao começo depois de uma resposta do Fetch sem erro. Cada nova tentativa é um evento ([decisão 18](0018-the-client-reports-what-happens.pt-BR.md)).

**O erro 1**, um offset fora do log, também vem para um acima do fim. Antes de parar, o cliente pergunta ao ListOffsets onde o log começa e termina, e põe os dois no erro:

- Abaixo do começo: o offset foi descartado, e a diferença diz quantos offsets se foram.
- Acima do fim: o offset nunca existiu neste log, ou o log foi refeito.
- Entre os dois: o log mudou nesse meio-tempo, e o erro só diz os dois números.

Se essa pergunta falhar, por qualquer motivo, o cliente para do mesmo jeito, sem os números e sem nova tentativa.

## Consequências

- Um broker que nunca volta é tentado para sempre, uma vez a cada 5 segundos, e cada tentativa é avisada.
- Com uma cota, o cliente ainda deve avançar: o broker reduz cada Fetch ao que cabe na janela da cota. Testado com um Kafka real e 10 kB por segundo: 300 kB em batches de 5 kB chegaram todos, em uns 47 segundos que foram quase só esperas.
- Mas o primeiro batch vem inteiro, então um maior que a janela, que por padrão são uns 10 segundos da cota, nunca vem. Também testado: um batch de 200 kB não veio em 60 segundos, e para o `librdkafka` também não. Quem opera vê só eventos de cota, sem fim, e nenhum record. A saída é aumentar a cota: o cliente segue sozinho, do mesmo offset.
- Um nome de tópico errado leva um minuto para parar o cliente. Em troca, um tópico em criação não o para.
- Os offsets que se foram não são uma contagem de records: a compactação e os batches de controle deixam buracos.
- Com um cliente e um broker, a espera não precisa de uma parte aleatória, que o cliente do próprio Kafka tem.
- Que um offset bom nunca recebe o erro 1 enquanto o Kafka volta foi visto em um restart e em uma morte. Não está provado.
- A [decisão 25](0025-how-a-connection-opens-and-closes.pt-BR.md) acrescenta o que acontece antes do primeiro record: uma partição que não existe é como o erro 3, e cada erro diz em que passo foi.
- A [decisão 52](0052-no-broker-and-no-error.pt-BR.md) acrescenta outro caso em que o cliente tenta de novo: um Metadata sem erro e sem nenhum broker.
