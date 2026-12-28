# 70. Qual erro do MCP vem primeiro, em Rattle

[English](0070-which-error-comes-first.md) · **Português (Brasil)** · [Español (Latinoamérica)](0070-which-error-comes-first.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Uma linha pode estar errada de mais de um jeito, e recebe um erro só. O [contrato](../mcp.pt-BR.md) diz os códigos, mas não qual vem primeiro. As bibliotecas oficiais não concordam: com uma versão que ninguém fala e sem `clientCapabilities`, o Go responde `-32022` e o Python `-32602`. Antes do `initialize`, o Go responde `-32600` e o Python `-32602`.

O servidor em Rattle não tem uma biblioteca que escolha por ele. A especificação dele precisa de uma resposta para cada linha, ou não há o que provar.

## Opções

- **Copiar uma das duas bibliotecas.** Então a especificação é o que um programa dos outros faz, com os acidentes dele: a de Go troca `1.5` por `1` no `id`.
- **Deixar a ordem aberta.** Então uma prova aceita qualquer um dos erros, e diz menos.
- **Uma ordem só, a nossa.** Cada passo só olha para o que os anteriores acharam bom.

## Decisão

**Uma linha sem um `id` bom, ou sem `method`, não recebe resposta.** Um `id` bom é um texto, ou um número inteiro de qualquer tamanho, escrito só com dígitos e talvez um sinal de menos. `null`, `1.5`, `1.0` e `1e2` não são bons, e uma chamada com um deles não roda. Uma linha que não é JSON também não recebe resposta.

**Para todas as outras, o primeiro destes erros:**

| Passo | Erro | Quando |
|---|---|---|
| 1 | `-32600` | Não é um pedido de JSON-RPC 2.0: outro `jsonrpc`, ou um `method` que não é um texto |
| 2 | `-32022` | O `_meta` pede uma versão que o servidor não fala |
| 3 | `-32602` | O `_meta` não é um objeto, a versão dele não é um texto, ou ele é de `2026-07-28` sem um objeto em `io.modelcontextprotocol/clientCapabilities` |
| 4 | `-32601` | A versão não tem esse método |
| 5 | `-32600` | É `tools/list` ou `tools/call` de `2025-11-25`, e não veio um `initialize` |
| 6 | `-32602` | O `params` não é um objeto, ou não tem o que o método precisa |

**Um pedido sem versão é de `2025-11-25`,** e um que diz essa versão também. Se `params` não é um objeto, não há versão nele: o erro é o do passo 6, depois dos erros dos passos 4 e 5.

**Um `initialize` bom tem um texto em `protocolVersion`,** e qualquer texto serve: a resposta oferece `2025-11-25`. Sem ele, o erro é `-32602`, e a conversa não começa. O resto não é usado, então nada é exigido dele. Um segundo `initialize` recebe a mesma resposta.

**Se a conversa começou só importa para `2025-11-25`.** Um pedido de `2026-07-28` é aceito antes e depois de um `initialize`. O Go também faz assim, e o Python recusa depois de um.

**`null` é o mesmo que nada,** também em `arguments`. A biblioteca não sabe quais ferramentas existem: ela entrega o nome, e o servidor diz se há uma.

Essa ordem é só do servidor em Rattle. Ela não está no contrato, porque os outros dois são diferentes dela e entre si.

## Consequências

- Provado: cada linha recebe a decisão da sua fileira na tabela, nenhuma linha tem duas, e uma linha que não é JSON não recebe nada. O que uma chamada entrega é o que a linha diz. A conversa só começa com um `initialize` bom. O `decide` nunca entra em pânico, e sempre termina.
- Só testado: que os nomes na tabela são os do protocolo. Se a tabela e o programa tivessem o mesmo nome errado, a prova passaria, e as linhas dos clientes oficiais não.
- A comparação dos servidores só tem casos em que os três concordam. Agora ela tem um pedido sem `clientCapabilities`.
- O servidor corta a entrada em linhas e limita o tamanho delas. A biblioteca não.
