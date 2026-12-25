# 46. O primeiro defeito dá o motivo

[English](0046-the-first-defect-gives-the-reason.md) · **Português (Brasil)** · [Español (Latinoamérica)](0046-the-first-defect-gives-the-reason.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 39](0039-what-is-refused-and-what-stops.pt-BR.md) diz que o motivo de uma recusa é um de uma lista fixa de textos. Nenhum texto tinha a lista, nem dizia qual motivo vale quando uma mensagem tem dois defeitos. Agora três consumers leem o mesmo tópico, e as tabelas deles têm de ser iguais ([plano](../plan.pt-BR.md#três-consumers-que-se-conferem)).

A página do formato também dizia que um decoder recusa uma versão que não é 1, enquanto a decisão 39 diz que ela para o consumer.

## Opções

- **Todos os defeitos de uma mensagem,** em um texto só. Mais para ler, e mais para manter igual em três linguagens.
- **Só o primeiro,** em uma ordem escrita.
- **Para o que o decoder recusa:** um motivo para cada caso, ou um para todos.

## Decisão

**Só o primeiro defeito conta.** A lista tem 18 motivos e está no [formato da mensagem](../message-format.pt-BR.md#o-que-um-consumer-recusa-e-em-que-ordem), com a ordem: o valor, a mensagem, a chave, o horário do record e depois os campos, na ordem dos bytes. O caractere zero vem por último, com um motivo só para todos os textos.

**Um motivo só para tudo o que o decoder recusa:** `malformed message`. Os bytes `01 07` têm uma flag desconhecida e também terminam cedo demais. Qual dos dois defeitos um decoder vê primeiro depende de como ele foi escrito, e não do formato.

**A versão é verificada antes de qualquer outra coisa na mensagem.** Se ela é desconhecida, o consumer para, mesmo sem chave e sem horário.

**Um record sem valor e um com 0 bytes** têm motivos diferentes, já que o `payload` é igual nos dois.

## Consequências

- Com `malformed message`, a tabela não diz o que estava errado. Os bytes estão em `payload`, e podem ser decodificados de novo.
- Uma mensagem com dois defeitos mostra só um. Depois que o producer é corrigido, o outro pode aparecer.
- O `testdata/records-v1.json` tem cada motivo sozinho, e cada um com tudo o que vem depois também errado. Um teste compara os motivos do arquivo com a lista da página, nos três idiomas.
- Um motivo novo, ou outra ordem, muda a página, esse arquivo e os três consumers.
