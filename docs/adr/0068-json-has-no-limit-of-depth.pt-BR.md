# 68. O Rattle lê JSON sem limite de profundidade

[English](0068-json-has-no-limit-of-depth.md) · **Português (Brasil)** · [Español (Latinoamérica)](0068-json-has-no-limit-of-depth.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O servidor MCP em Rattle recebe do assistente uma linha de JSON para cada pedido, e o Rattle não tem biblioteca para isso. Então o `rattle/json` lê JSON por conta própria, e o que ele aceita tem de estar escrito antes de ser provado.

A [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259) diz como o JSON é escrito, e deixa algumas escolhas em aberto: quantas listas podem estar uma dentro da outra, o que significa um nome que vem duas vezes, e o que fazer com `"\ud800"`, que é metade de um caractere.

Um leitor recursivo, que se chama de novo para cada lista dentro de outra, usa mais pilha a cada uma, e uma linha longa de `[` pode derrubar o programa. As provas não enxergam a pilha.

## Opções

- **Um limite de profundidade.** Mantém a pilha pequena. Mas é uma regra a mais, com um número que ninguém pediu, e uma linha boa seria recusada. As bibliotecas dos outros dois servidores não concordam em um: a do Python recusou 200 listas, uma dentro da outra, e a do Go aceitou 250.
- **Sem limite, e um leitor recursivo.** É curto, mas o tamanho da linha decide quanta pilha ele usa.
- **Sem limite, e um laço.** O que não terminou fica em uma lista na memória, e não na pilha. Dá mais trabalho para provar.

## Decisão

**Não há limite de profundidade, e o leitor é um laço.** Um valor também é guardado como uma lista só, sem nada dentro de nada. Então olhar dentro dele e liberá-lo também são laços.

**O tamanho da linha fica com quem chama.** A memória cresce com a linha e com mais nada, então quem limita a linha limita a memória. A biblioteca não conhece os 64 KiB dos servidores MCP.

**Metade de um par é recusada.** A gramática da RFC a permite, e diz que não dá para prever o que os programas fazem com ela. Ela não é um caractere, e não tem UTF-8. A biblioteca do servidor em Python também a recusa, e a do Go a aceita. As duas metades juntas são um caractere.

**Um nome que vem duas vezes fica duas vezes, e o último é o que é encontrado.** As bibliotecas padrão do Python e do Go também encontram o último.

**Há uma resposta só para uma linha ruim:** ela não é JSON. A resposta não diz onde nem por quê, porque ninguém lê isso. O que não é UTF-8 também é uma linha ruim.

**Um número guarda os bytes como vieram.** Então `20`, `20.0` e `2e1` continuam diferentes, e nenhum número é grande demais.

## Consequências

- Provado: uma linha só é aceita se ela toda é um valor JSON em UTF-8, com essa única diferença da RFC, e uma linha assim nunca é recusada. O valor é o que está escrito. A leitura nunca entra em pânico, e sempre termina.
- Só testado: um milhão de listas, uma dentro da outra, são lidas e liberadas sem acabar com a pilha.
- Só medido: o tempo dobra quando a linha dobra. No pior caso encontrado, uma linha só de `[`, a memória é de 48 bytes para cada byte da linha: cerca de 3 MB para 64 KiB.
- Os textos e os nomes de um valor estão em UTF-8, e os seus números são números de JSON. Os tipos garantem isso, e está provado que essa garantia nunca recusa uma linha boa. A primeira versão deixou o UTF-8 sem prova. Quem escreve JSON precisa das duas coisas.
- Quem chama e não limita a linha não limita a memória.
