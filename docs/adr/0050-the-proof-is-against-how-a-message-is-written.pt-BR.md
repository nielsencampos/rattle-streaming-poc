# 50. A prova é contra o jeito de escrever a mensagem

[English](0050-the-proof-is-against-how-a-message-is-written.md) · **Português (Brasil)** · [Español (Latinoamérica)](0050-the-proof-is-against-how-a-message-is-written.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O decodificador em Rattle transforma os bytes de um record nos campos da [versão 1](../message-format.pt-BR.md). A [decisão 46](0046-the-first-defect-gives-the-reason.pt-BR.md) precisa de três casos separados: uma mensagem, uma malformada e uma versão desconhecida, que para o consumer. Uma prova diz que o programa faz o que uma definição diz. Se a definição é outro decodificador, o mesmo erro pode estar nos dois, e um decodificador que recusa bytes bons também passa.

A [decisão 12](0012-a-binary-message-of-our-own.pt-BR.md) diz que o código em Rattle que lê strings e arrays para o Kafka também os lê aqui. Na hora de fazer o decodificador, isso se mostrou errado: nas mensagens do Kafka, qualquer tamanho negativo é uma string nula, e aqui só o -1 é.

## Opções

- **Provar contra uma definição que lê.** É curta, mas repete o programa.
- **Provar contra uma definição que escreve,** e mostrar que a leitura encontra o que foi escrito, e só isso.
- **Para o UTF-8:** uma definição nossa ou a da biblioteca do Rattle.

## Decisão

**Três respostas.** `decode` dá a mensagem, `UnknownVersion` com o número, ou `Malformed`, que não diz o que está errado. Nenhum byte também é `Malformed`, mas o motivo é outro, `empty message`: quem chama confere isso antes.

**A definição só escreve.** O `specs/Written.antt` segue a tabela do formato, campo por campo, e diz quais mensagens são válidas: os números e os tamanhos cabem, e os textos são UTF-8. Está provado que:

- Uma mensagem devolvida é válida e é escrita com exatamente os bytes que chegaram.
- Toda mensagem válida é encontrada em seus bytes, então bytes bons nunca são recusados, e duas mensagens nunca têm os mesmos.
- `Malformed` quer dizer nenhum byte, ou um primeiro byte 1 sem nenhuma mensagem válida que tenha aqueles bytes.

**A definição de UTF-8 é a da biblioteca do Rattle,** que segue a seção 3.9 do padrão Unicode. Um erro nela estaria no programa e na prova. Por isso, os testes comparam o `decode` com o Python: todas as sequências de 1 e 2 bytes, e os limites das de 3 e 4.

**Só o `rattle/wire` é compartilhado com o cliente Kafka,** os números e os bytes. As strings são lidas por um código próprio. É isso que muda na decisão 12.

**O que não é defeito aqui:** o caractere zero, um ID vazio ou repetido, um número fora dos limites e qualquer `status`. O caractere zero, o `event_id` vazio e os limites têm um motivo na decisão 46, e quem o dá é o validador.

## Consequências

- Um erro na definição, como dois campos na ordem errada, não é visto pela prova. Os exemplos do `testdata/message-v1.json` o veem.
- A quantidade de IDs vem da mensagem, e não reserva memória.
- Que o programa não fica sem memória nem sem pilha é só testado, com 100.000 IDs.
