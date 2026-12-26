# 41. O consumer reconhece o log onde parou

[English](0041-the-consumer-recognizes-the-log.md) · **Português (Brasil)** · [Español (Latinoamérica)](0041-the-consumer-recognizes-the-log.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 22](0022-where-the-client-connects-and-starts.pt-BR.md) deixou um ponto cego. Se o tópico é refeito, ou o Kafka perde o fim do log, e o log depois cresce além do offset salvo, o cliente segue dali e perde records, sem nenhum aviso. O offset mora no PostgreSQL, então pode durar mais do que o Kafka de onde veio.

Enquanto o log é menor que o offset, o Kafka responde com o erro 1 e o cliente para. O problema é só um log que cresceu.

## Opções

- **Aceitar, e só escrever isso.** Registros se perderiam em silêncio, e é isso que este projeto não faz.
- **Perguntar ao Kafka a identidade do tópico.** Precisa de uma versão mais nova do Metadata, com o codec e as provas dela. Não veria um log que perdeu o fim, já que o tópico é o mesmo.
- **Ler de novo o último record que foi salvo**, e comparar.

## Decisão

`consumer_offsets` também guarda o último record antes do offset: o offset, o horário e a chave dele. Eles mudam no mesmo comando que `next_offset`.

Quando o consumer começa e há um offset salvo, ele pede ao Kafka a partir desse último record, e não do próximo. O primeiro record que vem tem de ter o mesmo offset, o mesmo horário e a mesma chave. Se tem, o consumer o deixa de fora e segue. Se não, ele para com um erro próprio, e não salva nada.

**A saída é manual.** O tópico ganha outro nome, no producer e no consumer, e o producer é iniciado de novo, para reenviar a última semana. O nome novo não tem offset, então é lido desde o começo.

## Consequências

- As versões que vêm de novo não mudam nada nas tabelas, já que a primeira chegada é a que conta.
- Com um nome novo, os records recusados dos dois logs não se misturam. Com o mesmo nome, dois deles poderiam ter o mesmo offset, e o segundo daria o erro `23505` e pararia o consumer.
- Ele só olha quando o consumer começa. Se o Kafka perde o fim do log com o consumer rodando, e o log cresce antes de ele se conectar de novo, nada mostra isso até o próximo início.
- Se o último record não está mais no log, o consumer para, mesmo sem nada perdido. O nosso tópico guarda tudo e não tem compactação, então isso não acontece aqui.
- Dois records diferentes com o mesmo offset, o mesmo horário e a mesma chave não seriam distinguidos.
- O producer lembra na memória o que o Kafka confirmou. Depois que o Kafka perde records, ele tem de ser iniciado de novo.
- A [decisão 47](0047-a-row-that-is-already-there.pt-BR.md) muda como ele para em uma recusa que já existe: com um erro próprio, e não com `23505`.
- O nome do tópico é a `TREMOR_TOPIC`, para o producer, os consumers e o `create-topic` ([configuração](../consumer.pt-BR.md#configuração)).
