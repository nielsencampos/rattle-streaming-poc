# 11. confluent-kafka para o producer

[English](0011-confluent-kafka-for-the-producer.md) · **Português (Brasil)** · [Español (Latinoamérica)](0011-confluent-kafka-for-the-producer.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O producer é em Python, e o cliente que este projeto escreve em Rattle só lê. Os batches precisam chegar sem compressão, já que o cliente em Rattle não descomprime.

## Opções

- **`kafka-python`.** Todo em Python, fácil de ler e de instalar.
- **`aiokafka`.** Para programas com `asyncio`. O nosso faz uma coisa de cada vez.
- **`confluent-kafka`.** Uma camada em Python sobre a librdkafka, uma biblioteca em C que muitas linguagens usam.

## Decisão

`confluent-kafka` 2.16.2, com `acks=all`, `enable.idempotence=true` e `compression.type=none`. O tópico também tem `compression.type=uncompressed`, então nem outro producer consegue trazer batches comprimidos.

**Um producer sem resposta é trocado.** Se alguma mensagem não tem resposta depois de 30 segundos, o programa desiste do que sobrou, avisa no log e cria um `Producer` novo. Só o que o broker confirmou conta como enviado, então o resto vai de novo na próxima leitura do feed.

O motivo é um defeito do `librdkafka` 2.16.0, a [issue 5301](https://github.com/confluentinc/librdkafka/issues/5301), ainda aberta. Um Kafka que está parando pode dizer que não há brokers, e que ninguém lidera o tópico. A biblioteca então remove o único broker que conhece e, dependendo de uma corrida, nunca mais conecta. Ela não dá nenhum erro. A opção dela para isso, `metadata.recovery.rebootstrap.trigger.ms`, não ajudou.

## Consequências

- As novas tentativas da biblioteca não repetem uma mensagem nem mudam a ordem, graças à idempotência.
- Isso vale para um mesmo `Producer`. Um novo pode repetir uma mensagem que o Kafka tem e não conseguiu confirmar, e mandá-la depois de outras mais novas. O consumer ignora o que já tem, e uma versão antiga nunca substitui uma mais nova.
- Depois de reiniciar, tudo o que está nos feeds vai de novo, e o consumer ignora o que já tem.
- Uma versão de um evento só conta como enviada quando o broker confirma. Até lá, o feed é pedido inteiro de novo.
- Há código C no producer. Nada sobre o producer é provado, então nenhuma afirmação do projeto depende dele.
- Um teste lê os arquivos do Kafka e confere que os batches não têm compressão.
