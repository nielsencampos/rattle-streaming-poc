# 29. Um comando por linha, enviados em grupos

[English](0029-one-command-per-row-in-groups.md) · **Português (Brasil)** · [Español (Latinoamérica)](0029-one-command-per-row-in-groups.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Um lote tem muitas linhas. O tempo para salvá-lo, em um PostgreSQL 19 real, no Docker desta máquina, a mediana de 5 execuções, com um cliente em Python:

| Linhas | Uma ida por linha | Tudo enviado junto | Um comando, com arrays |
|---|---|---|---|
| 1 | 1,1 ms | 0,7 ms | 0,8 ms |
| 250 | 27,1 ms | 8,8 ms | 5,8 ms |
| 2.500 | 282,3 ms | 84,4 ms | 53,8 ms |

Enviar tudo junto tem uma armadilha. Se ninguém lê as respostas, elas enchem a memória da conexão, o PostgreSQL para de ler, e os dois lados esperam para sempre. Aconteceu depois de 194.000 linhas.

## Opções

- **Uma ida por linha.** Simples, e a mais lenta.
- **Um comando com arrays,** de `unnest`. O mais rápido. Mas se o lote tem o mesmo terremoto duas vezes, o que é normal aqui, o PostgreSQL recusa com o erro `21000`.
- **Um comando por linha, todos juntos.** O mesmo terremoto duas vezes funciona, em ordem. Precisa de um limite.
- **Enviar e ler ao mesmo tempo.** Sem limite, e o mais difícil de provar.

## Decisão

Um comando por linha, em grupos de no máximo 1.000. Depois de cada grupo vem um `Sync`, e o cliente lê todas as respostas dele antes de enviar o próximo. Os grupos ficam na mesma transação. Se um deles falha, o seguinte não é enviado.

As respostas a 1.000 linhas têm uns 21.000 bytes, longe do que uma conexão guarda.

## Consequências

- O consumer não precisa procurar eventos repetidos em um lote.
- É mais lento do que arrays, uns 30 ms em 2.500 linhas. O Kafka traz uns 250 eventos por dia.
- Uma tabela com triggers que mandam um aviso longo por linha ainda poderia encher a conexão. As nossas não têm nenhum, e o limite de tempo acabaria com a espera.
- A provar: que nenhum grupo passa do limite, e que o próximo espera pelas respostas.
