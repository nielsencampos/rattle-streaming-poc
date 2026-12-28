# Diário da Fase 6: os servidores MCP

[English](phase-6.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-6.es-419.md)

O que foi tentado, o que travou, como foi resolvido e quanto tempo levou. Um assistente de IA faz o trabalho. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

28/12/2026, em um contêiner na nuvem com 4 núcleos, Docker e sem o compilador do Rattle. Nada aqui foi provado.

**As versões do plano ainda valem.** `mcp` 2.4.1 e `modelcontextprotocol/go-sdk` 1.9.1 são as últimas estáveis. Um servidor com uma tool foi escrito com cada uma, e recebeu as mesmas linhas pela entrada padrão. O de Python rodou no Python 3.15.3.

**O protocolo tem duas formas.** A versão 2026-07-28 não tem troca de abertura: cada pedido diz a sua versão. As versões até a 2025-11-25 começam com `initialize`. As duas bibliotecas responderam às duas. Os três servidores vão responder na 2026-07-28 e na 2025-11-25.

**As duas bibliotecas não respondem do mesmo jeito:**

| O que foi enviado | Go | Python |
|---|---|---|
| Uma tool que não existe | Um erro do protocolo, `-32602` | Uma resposta da tool, marcada como erro |
| Uma linha que não é JSON | Sai, com código 0 | Não diz nada, e continua |
| Vários pedidos em uma linha | Responde a eles | Não diz nada |
| Um erro dentro da tool | O texto dele vai para o assistente | Só vai o nome da tool |

O Python também aceitou o texto `"3"` como número. Então cada servidor confere os valores por conta própria, e o contrato diz quais diferenças podem ficar.

**O que mais foi visto, só lendo:**

- O cliente PostgreSQL em Rattle prepara uma pergunta por conexão.
- O CI compara a pasta `rattle/` inteira com a imagem pública do consumer, então até uma pasta que o consumer não usa pediria uma imagem nova.
- O `tremor_mcp` pode ter 5 conexões, e cada assistente aberto inicia um servidor próprio.
- Nenhum índice ajuda uma busca por data ou por magnitude.

O mantenedor aprovou cinco escolhas: um [ensaio](../plan.pt-BR.md#um-ensaio-dos-servidores-mcp) no fim da fase, as duas versões do protocolo, uma comparação da imagem que deixa de fora as pastas novas, a região como uma caixa, e só `earthquake` nos maiores e nas contagens. O [plano](../plan.pt-BR.md#tools-do-mcp) as tem.

**Não verificado:** qual versão do protocolo cada assistente fala, e quanto tempo as consultas levam com o catálogo inteiro.
