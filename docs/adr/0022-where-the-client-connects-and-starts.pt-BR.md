# 22. Onde o cliente conecta, e por onde começa

[English](0022-where-the-client-connects-and-starts.md) · **Português (Brasil)** · [Español (Latinoamérica)](0022-where-the-client-connects-and-starts.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O Metadata traz o endereço que o broker anuncia, e um cliente comum segue para ele. O nosso só conecta em `127.0.0.1`, e o nosso próprio Compose anuncia `localhost`. E um cliente sem offset salvo tem de começar em algum lugar, e um padrão errado perde records ou os repete.

## Opções

- **O endereço:** segui-lo, o que exige nomes e DNS; recusar qualquer um que não seja `127.0.0.1`, o que recusaria o nosso próprio Kafka; ou ficar na conexão que já funciona.
- **O começo:** um padrão, como o `auto.offset.reset` do Kafka; ou uma escolha que quem usa tem de escrever.

## Decisão

- O cliente fica em `127.0.0.1` e na porta que recebeu. O endereço anunciado vai em um evento e não é usado.
- Com mais de um broker, ou se o líder da partição não for o único que existe, o cliente para com erro: o Metadata v4 não diz qual deles está do outro lado da conexão. Os códigos de erro do Metadata vêm primeiro: um broker que está parando dá o erro 5 e o líder -1, e aí o cliente tenta de novo ([decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md)).
- Quem usa escolhe `At(offset)` ou `Earliest`, sem padrão. Não existe "o mais recente", que pula records em silêncio.
- `Earliest` pergunta ao ListOffsets uma vez, e dali em diante o cliente segue o próprio offset. Serve para quando ainda não há nada salvo ([decisão 5](0005-the-offset-lives-with-the-data.pt-BR.md)).

## Consequências

- Um cluster com mais de um broker precisa de uma nova decisão.
- Sem nenhum broker e sem erro, o cliente tenta de novo ([decisão 52](0052-no-broker-and-no-error.pt-BR.md)).
- **Um ponto cego:** se o tópico for apagado e refeito, e passar do offset salvo, o cliente continua dali e perde o que veio antes. O Metadata v4 não traz a identidade do tópico, então nada mostra isso. Se o novo tópico ainda for menor, o erro 1 para o cliente.
- **O mesmo acontece se o Kafka perde o fim do log,** como em uma queda de energia, e o log depois cresce além do offset salvo. Os records que vieram no lugar dos perdidos nunca são entregues.
- Um Kafka 4.4.0 real mostrou os dois, três vezes cada. Um tópico refeito, com o offset salvo em 5 e 8 records novos: só vieram os do 5, do 6 e do 7, sem nenhum aviso. Um log cortado de 10 records para 8, e depois mais 4: o cliente continuou do 10, e os novos do 8 e do 9 nunca vieram. Enquanto o log era menor que o offset salvo, o erro 1 parou o cliente. O log foi cortado à mão, com o Kafka morto. Não foi uma queda de energia de verdade.
- **Para a Fase 5:** o offset fica no PostgreSQL ([decisão 5](0005-the-offset-lives-with-the-data.pt-BR.md)), então pode sobreviver a um Kafka que foi refeito. A [decisão 41](0041-the-consumer-recognizes-the-log.pt-BR.md) diz o que o consumer faz com isso.
