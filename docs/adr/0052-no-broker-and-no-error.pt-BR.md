# 52. Sem nenhum broker e sem erro, o cliente tenta de novo

[English](0052-no-broker-and-no-error.md) · **Português (Brasil)** · [Español (Latinoamérica)](0052-no-broker-and-no-error.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O cliente em Rattle para se o Metadata não tiver exatamente um broker ([decisão 22](0022-where-the-client-connects-and-starts.pt-BR.md)). Essa regra era sobre clusters com mais de um, e pegava também uma lista vazia. Um Kafka que está parando dá o erro 5 com essa lista, e os erros vêm primeiro, então o cliente tenta de novo. Mas, sem erro nenhum, ele parava de vez, e alguém tinha que iniciá-lo outra vez.

Um broker falso mostrou isso. O código do Kafka 4.4.0 diz como um de verdade poderia fazer o mesmo. Para responder ao Metadata, o `KafkaApis.scala` lê primeiro o tópico e depois a lista de brokers. Cada um lê o estado do cluster no seu próprio momento, no `KRaftMetadataCache.java`. Se o broker for marcado como indisponível entre os dois, o tópico vem sem erro e com um líder, e a lista vem vazia.

**Isso foi lido, e não visto acontecer.** Um Kafka de verdade foi congelado por 20 segundos com `docker pause`, 8 vezes. O próprio log dele diz que ele foi marcado como indisponível em todas, e como disponível de novo no mesmo milissegundo. Isso não acontece sempre: em outras máquinas, um Kafka congelado pelo mesmo tempo às vezes nem foi marcado. Nenhuma das 32.000 respostas que esperavam a volta dele tinha a lista vazia. E nenhuma das 80 quedas do [diário da Fase 5](../journal/phase-5.pt-BR.md) parou o cliente.

No código que foi lido, um líder -1 vem sempre com um erro. Então a resposta do broker falso, com -1 e sem erro, não é uma que esse código dá.

## Opções

- **Parar**, como antes: a regra é simples, mas uma queda que passa sozinha deixa o cliente parado.
- **Tentar por 60 segundos e parar**, como com um tópico que não existe.
- **Tentar de novo para sempre**, como com o erro 5.

## Decisão

- Sem erro no tópico e na partição, e sem nenhum broker na lista, o cliente tenta de novo para sempre. As esperas são as do erro 5, a partir do mesmo offset ([decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md)).
- O líder que vier nessa resposta não importa.
- Cada tentativa é um evento, com o motivo: `Brokers`, e uma contagem de 0.
- Os códigos de erro continuam vindo primeiro.
- O cliente continua parando com mais de um broker, e com um líder que não é o único broker.

## Consequências

- A prova estava certa, e a regra não: o cliente fez exatamente o que a especificação dizia, e a especificação não previa este caso.
- Três leis em `rattle/tremor_kafka/client/lemmas/LoopLaws.antt` dizem isso para qualquer número: nenhum broker tenta de novo, qualquer outro número para, e qualquer outro líder também.
- Um broker que sempre dá uma lista vazia é tentado para sempre, uma vez a cada 5 segundos, e cada tentativa é avisada. Quem roda o cliente precisa olhar os eventos.
- Os consumers em Python e em Go usam outras bibliotecas. Esta decisão não é sobre eles.
