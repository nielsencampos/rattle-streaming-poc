# 71. As respostas do MCP são especificadas pelo que quem lê encontra

[English](0071-an-answer-is-what-a-reader-finds.md) · **Português (Brasil)** · [Español (Latinoamérica)](0071-an-answer-is-what-a-reader-finds.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Depois de dizer o que uma linha pede ([decisão 70](0070-which-error-comes-first.pt-BR.md)), o `rattle/tremor_mcp` escreve a resposta. As duas versões do protocolo pedem coisas diferentes. No código das bibliotecas oficiais, `2026-07-28` precisa de `resultType` em todo resultado, e de `ttlMs` e `cacheScope` nos de `server/discover` e `tools/list`. Em `2025-11-25`, nenhum deles existe.

A resposta tem muitas palavras fixas, então é fácil a especificação ser uma cópia do programa, e aí ela não prova nada.

## Opções

- **A especificação dá o valor inteiro,** na ordem do programa. Ela é curta, e é o programa de novo.
- **Ela diz o que quem lê encontra em cada nome, e quais nomes há.** Nada nela diz como o valor é montado.

## Decisão

**A segunda,** em `specs/Answers.antt`. A lista de nomes é exata, então nada mais sai, e uma resposta nunca tem um resultado e um erro.

**Tudo o que o servidor diz de si vem de quem usa a biblioteca:** o nome, a versão, as instruções e as ferramentas. A biblioteca não confere as ferramentas.

**O que a biblioteca escolhe:**

| O quê | Escolha | Motivo |
|---|---|---|
| `ttlMs` e `cacheScope` | `0` e `private` | Ninguém guarda uma resposta velha. A biblioteca de Python faz o mesmo |
| `supportedVersions`, e `supported` do `-32022` | As duas versões | São as que o servidor responde |
| `serverInfo` em `_meta` | Em todo resultado de `2026-07-28` | O protocolo diz que os servidores deveriam |
| `isError` | Só quando é um erro da ferramenta | Como o contrato diz |
| A mensagem de um erro | Uma frase fixa para cada motivo | Ela não repete nada do pedido. Só o `requested`, no `-32022`, repete, porque o protocolo pede |

**O servidor diz que uma ferramenta não existe, e a biblioteca escreve o erro,** com `no_such_tool`.

## Consequências

- Provado: toda resposta tem o `id` do seu pedido, e uma linha sem um `id` bom nunca recebe uma. O código de cada erro é o da decisão 70. Quem lê a resposta de uma ferramenta encontra os mesmos bytes que o servidor entregou. Cada resposta é uma linha de JSON, sem byte abaixo de 32.
- Só testado: que os nomes dos campos são os do protocolo. A prova não veria o mesmo nome errado no programa e na especificação. Os modelos oficiais de Python, e as respostas dos nossos servidores em Python e Go, veem.
- O `-32603`, para um erro que ninguém esperava, não está aqui: a biblioteca não tem esse caso. O servidor em Rattle não precisa de um ([contrato](../mcp.pt-BR.md)).
