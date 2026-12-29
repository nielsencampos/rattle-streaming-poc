# 53. Como o consumer em Go lê o Kafka

[English](0053-how-go-reads-kafka.md) · **Português (Brasil)** · [Español (Latinoamérica)](0053-how-go-reads-kafka.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Go precisa de um cliente do Kafka. O de Python usa a `librdkafka`, e uma vez não voltou a ler depois de uma queda, sem causa conhecida ([decisão 49](0049-how-python-reads-kafka.pt-BR.md), [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). A `franz-go` 1.22.5 é escrita em Go, sem nada da `librdkafka`. Programas descartáveis a fizeram passar por quedas antes de qualquer código:

| O que foi feito | O que foi visto |
|---|---|
| Um Kafka 4.4.0 real morto 6 vezes, parado 6 e congelado 3, com 8 leitores de cada vez | Todos os leitores voltaram sozinhos, com todos os records, em ordem. O mais lento recebeu um record novo 6,1 s depois de ele entrar no log, e 10,1 s depois de um congelamento |
| Um broker falso que diz que não tem brokers, some por 2 s e volta, 60 vezes | Todos os leitores voltaram em até 10 s |

Zero em 120 é um bom sinal, e não uma prova. Pelo código e em testes, a biblioteca também faz isto:

| O que acontece | O que a `franz-go` faz |
|---|---|
| O offset não está no log | Pula para outro, exceto se for avisada para não pular |
| O Kafka anuncia um endereço | Vai para lá |
| O Kafka está fora | Não diz nada, exceto se um gancho perguntar |
| Uma transação termina | Esconde a marca dela, exceto se for avisada para não esconder |
| O tópico é recriado com o consumer rodando | Pede pela identidade do tópico, então o Kafka recusa. Nenhum protocolo mais antigo vê isso |
| Um lote está comprimido | Abre o lote |
| Um lote repete um offset | Pelo código, deixa de fora os records repetidos, em silêncio |

## Opções

- **Para o cliente:** `franz-go`; `confluent-kafka-go`, de novo com a `librdkafka`; `sarama` ou `kafka-go`, que não foram medidas.
- **Para um leitor que fica parado:** nada; um cliente novo no lugar dele, como em Python; ou sair, e deixar o Docker iniciar o programa de novo.
- **Para as marcas de transação:** escondê-las, ou pedi-las.

## Decisão

**`franz-go`, com toda a configuração escrita:** ler tudo, também as transações canceladas ([decisão 27](0027-records-of-aborted-transactions-come-too.pt-BR.md)); nunca pular para outro offset; só `127.0.0.1`, por IPv4, não importa o que o Kafka anuncie; e as esperas e os limites das decisões 19, 20 e 21.

**Um leitor que fica parado.** Depois de 30 segundos sem nada, o consumer pergunta ao Kafka, por uma conexão própria, onde o log termina. Se há records esperando duas vezes seguidas, e nada chega nesse meio tempo, ele sai com o código 1. Qualquer record, e uma pergunta sem resposta, recomeçam a conta. Um tópico que falta também, já que ele tem o seu próprio limite.

**As marcas de transação também vêm, e só movem a posição.** Elas contam no fim do log. Sem elas, um log que termina com uma pareceria ter records que nunca chegam, e o programa iniciaria de novo sem fim.

**Um offset nunca volta.** Cada record que a biblioteca entrega, também as marcas, tem de vir depois do anterior. Se não vier, o consumer para com `stopped: Kafka: offset N came after M`, e não salva nada dessa entrega. Lacunas são normais. Ele não põe os records em ordem nem deixa um de fora, o que esconderia um erro. Isto foi acrescentado em 26/12/2026.

**Um tópico recriado** dá o erro `UNKNOWN_TOPIC_ID`. Um Kafka que está iniciando também poderia dar esse erro, então ele tem os 60 segundos de um tópico que falta. Depois disso, o consumer para com `stopped: Kafka: UNKNOWN_TOPIC_ID: …`. No próximo início, a [decisão 41](0041-the-consumer-recognizes-the-log.pt-BR.md) diz que é outro log.

**Um erro que ninguém esperava** é `broke: KIND at PLACE`, com o código 1, como em Python.

**Nenhuma variável do próprio PostgreSQL.** O programa tira do seu ambiente toda variável que começa com `PG`, como `PGSERVICE` e `PGOPTIONS`: senão, o `pgx` usaria essas variáveis.

## Consequências

- Um leitor mudo de verdade leva cerca de 60 segundos para sair, e volta pelo Docker. Isso foi testado segurando as respostas de um Kafka real, porque a biblioteca nunca foi vista muda.
- **Um pânico em uma goroutine da biblioteca não pode ser capturado.** Ele encerra o programa com o código 2 e o texto do Go, em muitas linhas e fora do nosso formato. O Docker o inicia de novo.
- Um lote comprimido é lido, e um offset repetido em um lote se perde em silêncio: a biblioteca o deixa de fora antes da nossa conferência, que só vê o que ela entrega. O cliente em Rattle para nos dois casos. O nosso tópico não tem compressão, e o nosso producer não repete offsets. Se outro repetisse no fim do log, o consumer veria records que nunca chegam, e iniciaria de novo a cada minuto até alguém olhar.
- Depois de uma marca, o offset no banco é o seguinte ao último record, e não à marca. O próximo início lê a marca de novo.
- Uma queda é contada uma vez para cada tipo de erro, e de novo a cada 30 segundos.
- Fechar a biblioteca pode levar 2 segundos com um Kafka que não responde. O programa só espera meio segundo, para ficar nos 10 do `docker stop`.
- Não testado: uma cota, um CRC errado e uma queda de energia. O Docker iniciando o programa de novo é testado, com a imagem que veio depois.
