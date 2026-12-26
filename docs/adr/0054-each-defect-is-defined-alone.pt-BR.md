# 54. Cada defeito é definido sozinho

[English](0054-each-defect-is-defined-alone.md) · **Português (Brasil)** · [Español (Latinoamérica)](0054-each-defect-is-defined-alone.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O validador em Rattle diz o que fazer com um record: salvar o evento, recusá-lo por um dos 18 motivos do [formato da mensagem](../message-format.pt-BR.md#o-que-um-consumer-recusa-e-em-que-ordem), ou parar. O primeiro defeito dá o motivo ([decisão 46](0046-the-first-defect-gives-the-reason.pt-BR.md)). Uma definição que pergunta uma coisa depois da outra repetiria o programa, com os mesmos erros.

## Opções

- **Provar contra uma lista de perguntas, em ordem.** É curta, mas repete o programa.
- **Definir cada defeito sozinho, e a ordem à parte,** como faz a tabela da página.

## Decisão

**`check` recebe o horário, a chave e o valor de um record,** e dá `Event`, `Refused` com o motivo, ou `UnknownVersion` com o número. Em um `Event`, a profundidade e a magnitude sempre existem.

**O `specs/Checked.antt` tem três partes:** o que é cada um dos 18 defeitos, sem nada sobre os outros; a ordem deles, como uma lista; e o que cada resposta quer dizer:

- `Refused`: o record tem esse defeito, e nenhum dos que vêm antes dele na lista.
- `Event`: o valor é uma mensagem válida, escrita com exatamente aqueles bytes, os campos dela e o horário do record estão no evento, e o record não tem nenhum dos 18 defeitos.
- `UnknownVersion`: o primeiro byte é esse número, que não é 1.

**Os defeitos de 4 a 18 só existem em uma mensagem válida.** Então um record de outra versão não tem defeito nenhum, nem sem chave e sem horário, e sempre para o consumer.

Está provado que `check` sempre dá uma resposta que serve, que só uma resposta serve para cada record, e que todo `Event` está dentro de todos os limites, com um ID que é a chave.

**Um record sem horário tem de chegar como `None`.** O cliente Kafka já transforma nisso o -1 do Kafka. O `check` leria -1 como uma data, o último milissegundo de 1969.

## Consequências

- Um evento bom não pode ser recusado, e uma recusa não pode ter outro motivo, exceto se a definição estiver errada.
- Um limite, uma ordem ou um texto errado na definição não é visto pela prova. Os records do `testdata/records-v1.json` o veem, e os testes de cada limite também.
- Os textos dos motivos são só testados, contra os desse arquivo.
- Que o programa não fica sem memória nem sem pilha é só testado.
- O SQL, a linha do log e a parada ficam com o consumer.
