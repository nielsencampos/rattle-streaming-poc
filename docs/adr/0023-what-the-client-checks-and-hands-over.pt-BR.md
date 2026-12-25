# 23. O que o cliente confere nos records, e o que ele entrega

[English](0023-what-the-client-checks-and-hands-over.md) · **Português (Brasil)** · [Español (Latinoamérica)](0023-what-the-client-checks-and-hands-over.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O codec dá todos os batches e todos os records que vieram ([decisão 16](0016-the-codec-reads-all-the-client-chooses.pt-BR.md)), e o cliente escolhe. A Fase 5 também precisa da hora de cada record, para saber quando cada versão de um evento entrou no Kafka. Três perguntas estavam abertas: qual hora, o que fazer com números sem sentido, e quanto custa um defeito.

Um offset repetido não é só teoria. Em um batch v2 sem compressão, o `LogValidator` do Kafka (`assignOffsetsNonCompressed` e `validateBatch`) confere a contagem no cabeçalho do batch, mas não o `offset_delta` de cada record. Então, pela leitura do código, um producer com um bug pode mandar todos os records com a diferença 0, e o broker aceita. O consumidor do próprio Kafka, `CompletedFetch`, entregaria o primeiro e pularia os outros sem dizer nada. Um Kafka 4.4.0 real aceitou um batch assim, no pull request 6.

## Opções

- **Um record repetido ou fora de ordem:** pular, como o consumidor do Kafka; ou parar.
- **Uma soma que não cabe em 64 bits:** deixar que ela dê a volta, como em Java; usar o número mais próximo; ou parar.
- **Um record sem hora:** recusar; entregar -1; ou dizer que não há nenhuma.
- **Depois de um defeito:** entregar os records bons que vieram antes; ou nenhum da resposta.

## Decisão

**O que sai:** todo record do offset pedido em diante, na ordem, menos os dos batches de controle, cada um com offset, hora, chave, valor e cabeçalhos. O próximo offset é o que vem depois do último batch, mesmo que ele seja de controle ou não tenha nenhum record. Uma resposta sem nenhum batch e sem nenhum byte cortado é normal: nenhum record, e o mesmo offset outra vez.

**A hora**, em milissegundos: se for a do log, a maior do batch; se não for, a primeira do batch mais a diferença do record. O Kafka escreve -1 para "sem hora", e o cliente diz que não há nenhuma. Qualquer outro número sai como veio, até um negativo.

**O que para o cliente**, cada caso com o seu erro, que diz o offset:

| Erro | Quando |
|---|---|
| `BatchOrder` | um batch começa antes do fim do anterior, ou abaixo de 0 |
| `BatchEnd` | um batch termina antes do seu começo |
| `NextOffset` | o offset depois de um batch não cabe em 64 bits |
| `RecordOffset` | o offset de um record não cabe em 64 bits |
| `RecordOrder` | um record está repetido, fora de ordem ou fora do seu batch |
| `Time` | a hora de um record não cabe em 64 bits |
| `OnlyCut` | só veio o começo de um batch |
| `Behind` | todos os batches terminam antes do offset pedido |

**Onde ele olha:** um record antes do offset pedido também é conferido, menos a hora dele, que ninguém recebe. De um batch de controle, só o começo e o fim são conferidos, e não o que está dentro.

**Um defeito, nenhum record.** Os records bons que vieram antes dele, na mesma resposta, também não são entregues. Nada se perde, porque o offset não avança.

**As configurações:** um `max_wait_ms` ou um `min_bytes` abaixo de 1 também é recusado, porque o cliente perguntaria a um tópico vazio sem parar e sem pausa.

## Consequências

- Um batch ruim no log para o cliente sempre no mesmo lugar, até alguém olhar. O erro diz onde. O consumidor do Kafka seguiria em frente, com records faltando.
- Três records com a diferença 0 foram mandados a um Kafka real. O `kafka-dump-log.sh`, que lê o arquivo do broker, mostra os três no offset 0. Este cliente para, e não entrega nenhum. O consumidor em Java entrega o primeiro, e pula dois sem dizer nada. O `librdkafka` entrega os três.
- O custo de parar é que um batch assim segura a partição inteira, e uma nova execução para no mesmo lugar. A saída é à mão: olhar o batch com o `kafka-dump-log.sh`, decidir o que fazer com os records dele, e começar o cliente do offset seguinte. No teste, foi o offset 3, e ele seguiu.
- Se o decoder recusa um batch, como um comprimido, o offset no erro é o que foi pedido, e pode haver batches bons entre ele e o ruim.
- Os records bons antes de um defeito também esperam, até uma resposta inteira deles.
- No plano, `published_at` não pode ser nulo, e um record pode vir sem hora. O nosso producer sempre manda uma. A [decisão 39](0039-what-is-refused-and-what-stops.pt-BR.md) recusa o outro caso.
- Está provado que `choose` dá exatamente isso, para qualquer resposta, que os records saem em ordem, que nenhum dos pedidos falta, e que o próximo offset avança se veio algum batch. Que o broker mandou tudo o que tem é uma suposição.
