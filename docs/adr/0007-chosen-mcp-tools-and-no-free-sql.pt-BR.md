# 7. Tools de MCP escolhidas, e nada de SQL livre

[English](0007-chosen-mcp-tools-and-no-free-sql.md) · **Português (Brasil)** · [Español (Latinoamérica)](0007-chosen-mcp-tools-and-no-free-sql.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Assistentes de IA vão fazer perguntas sobre os terremotos por meio de um servidor MCP. A questão é quanta liberdade eles recebem.

## Opções

- **O servidor em Rattle.** Exigiria JSON-RPC e um parser de JSON completo, com pouca coisa que valha provar.
- **Uma tool que roda qualquer SQL.** Responde a tudo. Também deixa o modelo escrever consultas pesadas e entender errado as colunas.
- **Poucas tools, cada uma com um propósito.**

## Decisão

Um servidor em Python com o SDK oficial, `mcp` 2.4.1, e sete tools só de leitura: busca, maiores, um evento, revisões, contagens, eventos rejeitados e quão recentes são os dados. Não há SQL livre. O usuário do banco só pode fazer SELECT, com limite de tempo, e não enxerga `consumer_offsets`.

O [plano](../plan.pt-BR.md) mudou uma parte disto: a Fase 6 faz três servidores com as mesmas tools, em Rattle, Python e Go, e escreve as decisões do de Rattle. As tools, e nenhum SQL livre, ficam como estão aqui.

## Consequências

- O usuário do banco é a proteção de verdade. As tools só deixam o uso confortável.
- Todo parâmetro é validado, e toda lista tem um tamanho máximo.
- Uma pergunta fora das sete tools fica sem resposta até alguém criar uma tool.
- Os nomes de lugares vêm de fora. São dados, nunca instruções, e as descrições das tools dizem isso.
