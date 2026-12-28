# 69. O JSON é escrito a partir de valores sempre bons

[English](0069-json-is-written-from-values.md) · **Português (Brasil)** · [Español (Latinoamérica)](0069-json-is-written-from-values.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O servidor MCP em Rattle responde a cada pedido com uma linha de JSON. Então o `rattle/json` também precisa escrever, e o que ele escreve tem que ser JSON que o `read` aceita, sem quebra de linha no meio: a quebra de linha é onde a resposta termina.

Três coisas podem dar errado: um texto que não está em UTF-8, bytes que não são um número, e uma lista ou um objeto malformado. Alguém precisa garantir que nenhuma delas chegue à escrita.

## Opções

- **O `write` pode falhar.** Então quem chama precisa de uma resposta para um erro que nunca deveria acontecer.
- **O `write` pede valores bons.** Então quem chama precisa provar isso, e um programa sem prova pode quebrar a regra.
- **Não dá para criar um valor ruim.** O trabalho é feito uma vez só, na biblioteca.

## Decisão

**Um valor é sempre bom, e o `write` não pode falhar.** Um texto é criado de um `&str`, que está em UTF-8. Um número é criado de um `i64`, ou é um que foi lido. Uma lista é criada de valores, e um objeto, de nomes e valores. Nenhuma função recebe os bytes de um número, e nenhuma pede nada a quem chama.

**O `copy` pega uma parte de um valor que foi lido.** O servidor precisa dele para responder com o mesmo `id` do pedido, e um número mantém os bytes que tinha.

**Há um só jeito de escrever cada valor:** sem espaços, e com escape só para as aspas, a barra invertida e os 32 caracteres de controle. Os caracteres fora do ASCII saem como são, o `U+2028` também.

**A quebra de linha do fim não é escrita.** Quem envia a linha a coloca.

**Um nome que vem duas vezes em um objeto fica duas vezes.** A biblioteca não impede isso. Procurar por ele custaria tempo em cada objeto, e os nomes do servidor são fixos.

## Consequências

- Provado: o que o `write` dá é JSON do mesmo valor, pela mesma gramática que o `read` segue, e que não mudou. Então o `read` devolve o mesmo valor. Não há byte abaixo de 32. Os dígitos de um número criado de um inteiro são os daquele inteiro. A escrita nunca entra em pânico, e sempre termina.
- Só testado: um milhão de listas, uma dentro da outra, são copiadas e escritas sem faltar pilha. Os bytes são os que o Python escreve, para as ferramentas dos servidores MCP e para linhas sorteadas.
- Só medido: colocar um valor em uma lista ou em um objeto move os textos dele, e não copia os bytes. Os nós do valor ainda são movidos em cada nível.
- Um número com parte decimal só pode vir de uma linha que foi lida. As respostas dos servidores têm os decimais como textos ([decisão 65](0065-each-server-checks-the-values.pt-BR.md)), então hoje não é preciso mais nada.
