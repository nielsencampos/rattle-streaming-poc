# 57. O banco e o cliente do Kafka têm dois offsets

[English](0057-the-database-and-the-client-have-two-offsets.md) · **Português (Brasil)** · [Español (Latinoamérica)](0057-the-database-and-the-client-have-two-offsets.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O cliente do Kafka pergunta à função que salva até onde ela salvou, e a prova exige que essa resposta seja exatamente a posição do programa ([17](0017-the-function-says-how-far-it-saved.pt-BR.md)). Mas o banco sempre tem o offset depois do último registro salvo, e nunca o próximo offset do cliente ([56](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)). Os dois são diferentes quando o fim de uma resposta não tem nada para ler. Com os registros 10, 11 e 12, e marcas de transações em 13 e 14, o banco tem 13 e o cliente continua do 15.

O programa também precisa decidir o que fazer depois de uma tentativa que não disse que salvou. As regras estão nas decisões [40](0040-a-large-response-is-saved-in-parts.pt-BR.md), [41](0041-the-consumer-recognizes-the-log.pt-BR.md), [42](0042-after-not-known-read-the-offset.pt-BR.md) e [47](0047-a-row-that-is-already-there.pt-BR.md), em palavras.

## Opções

- **Dizer ao cliente o offset do banco.** Com `TryAgain`, ele esperaria 1 segundo à toa, e `Saved` sempre quer dizer o próximo offset do cliente.
- **Gravar no banco o próximo offset do cliente.** A decisão 56 diz que não: o último registro antes do offset deixaria de ser o que fica ao lado dele.
- **Guardar dois números, e provar que nenhum registro fica entre eles.**

## Decisão

**Dois números.** O programa guarda o offset do banco, para o `WHERE` da próxima parte, e a posição que disse ao cliente. Depois de uma parte:

- Com todos os registros salvos, ele responde `Saved`, e a posição é o próximo offset do cliente.
- Com alguns salvos, a resposta tem o offset do primeiro registro que não foi salvo, também quando ele é de uma versão desconhecida.

**As decisões são funções sem IO**, em `rattle/consumer`: `take_part` corta a próxima parte, `is_last` reconhece o último registro, `settle` é a tabela das decisões 42 e 47, e `saved_up_to` é a resposta ao cliente. O programa só faz o que elas dizem.

**A ordem não é conferida durante a execução.** O contrato do cliente já entrega registros com offsets que crescem, e um lema diz que é isso que `take_part` exige, também dos registros que sobram depois de uma parte. A decisão 56 tinha deixado esse ponto em aberto.

## Consequências

- Provado, para quaisquer registros: uma parte tem os primeiros, em ordem, pelo menos um e no máximo o que foi pedido. Ela só termina antes disso quando os registros acabam, ou quando o seguinte é de uma versão desconhecida. O erro de versão desconhecida só vem quando ele é o primeiro registro, e por isso tudo antes dele já está salvo.
- Provado: `settle` só diz que uma parte está salva se o offset lido é o que vem depois do último registro dela. Com um offset no meio, os registros antes dele são os que ela conta, e os outros, pelo menos um, podem ser uma parte depois dele.
- Provado: o que se diz ao cliente fica entre o começo e o próximo offset. Tudo o que está salvo fica antes, e o que falta fica ali ou depois. Depois que uma parte desses registros é salva, nunca é menor que o offset do banco, e nenhum deles fica entre os dois.
- Não provado aqui: que o offset lido é o que o banco tem, e que o programa chama essas funções. Isso vem com o programa.
- Depois de reiniciar, o cliente lê de novo as marcas de transações, o que não faz mal.
