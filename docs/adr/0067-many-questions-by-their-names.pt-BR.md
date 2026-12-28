# 67. Uma conexão tem várias perguntas, escolhidas pelo nome

[English](0067-many-questions-by-their-names.md) · **Português (Brasil)** · [Español (Latinoamérica)](0067-many-questions-by-their-names.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md) entrega uma pergunta ao `open`, e o `read` só pode fazer essa. O consumer não precisa de mais. O servidor MCP em Rattle tem sete tools e [oito consultas](0064-postgresql-writes-the-answer.pt-BR.md), em uma conexão que fica aberta.

Ele também tem de provar que só envia as consultas que estão escritas nele. Então o cliente tem de dizer qual pergunta saiu, e não só que uma saiu.

## Opções

- **Uma conexão para cada pergunta.** O `tremor_mcp` pode ter 5.
- **Preparar a pergunta de novo a cada vez.** O SQL iria para o `read`, que teria de conferi-lo a cada vez.
- **Uma lista, e a pergunta é escolhida pelo número.** É curta de provar, mas um número não diz nada a quem lê o programa, e uma consulta nova no meio da lista muda as outras.
- **Uma lista, e a pergunta é escolhida pelo nome,** como já é cada comando do `save`.

## Decisão

**O `open` recebe uma lista de perguntas, e a conexão a guarda.** Cada uma tem de começar com `SELECT`, ou nada é aberto. O programa dá os nomes, e o consumer chama a sua única pergunta de `question`, o nome que o cliente usava antes.

**O `read` recebe um nome, e o procura só nessa lista.** Ele nunca procura entre os comandos do `save`. Se o nome não está lá, nada é enviado, a conexão fecha, uma vez, e o erro é `NoQuestion`. O nome de um comando dá o mesmo.

**O cliente não confere se os nomes são diferentes.** O PostgreSQL recusa o segundo comando com o mesmo nome, com o erro `42P05`, e a conexão não abre.

Isto muda só a parte da decisão 35 sobre uma pergunta. O que uma pergunta pode ser, e o que um sinal faz, continuam iguais.

## Consequências

- Provado: o que o `read` envia é a pergunta da lista que tem aquele nome, com aqueles valores. Com um nome que não está na lista, nada sai. Toda pergunta de uma conexão começa com `SELECT`.
- Provado, para o consumer: qualquer pergunta que as suas conexões fazem é a do offset, com o nome `question`.
- Só testado, com um PostgreSQL 19 real: o erro `42P05`, para duas perguntas com o mesmo nome e para uma pergunta com o nome de um comando.
- Um nome errado custa a conexão. É um defeito do programa, e não algo que acontece no uso normal.
- Um `SELECT` ainda pode escrever, como diz a decisão 35.
