# 58. Um só comando para a regra dos IDs

[English](0058-one-command-for-the-rule-of-the-ids.md) · **Português (Brasil)** · [Español (Latinoamérica)](0058-one-command-for-the-rule-of-the-ids.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Os três consumers escreveram o seu SQL separados, cada um a partir dos textos, para que um erro de um não estivesse em todos ([decisão 56](0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)). Funcionou: as tabelas saíram iguais, e as diferenças mostraram o que cada um tinha deixado passar.

A regra dos IDs ([decisão 43](0043-an-old-id-points-to-the-current-one.pt-BR.md)) é o mais difícil dos comandos, e os três textos dela eram diferentes. Isso importa agora por dois motivos:

- **O de Python podia ler um índice inteiro a cada evento.** O PostgreSQL guarda o plano de um comando. Se a tabela quase não tinha linhas quando o `VACUUM` ou o `ANALYZE` olhou para ela, o plano de uma sessão que começava depois disso percorria todo o `earthquakes_pkey`, em vez de ir ao `earthquakes_superseded_by_idx`. A partir de uma tabela com 1 linha depois do `ANALYZE`, 2.000 eventos leram 2.109.497 linhas. Os dados ficaram certos.
- **A Fase 7 compara os programas.** Com um SQL diferente em cada um, ela compararia o SQL também.

O tempo de cada 1.000 eventos, com cada comando no consumer em Python, em 9 rodadas de 6.000 eventos:

| O comando | Mediana | De | Até |
|---|---|---|---|
| O de Python, antes | 0,223 s | 0,190 s | 0,252 s |
| O de Go | 0,217 s | 0,192 s | 0,232 s |
| O de Rattle | 0,201 s | 0,178 s | 0,229 s |

## Opções

- **Cada um com o seu,** e só corrigir o de Python. A Fase 7 compararia comandos diferentes.
- **Um texto só para todos os comandos.** Os outros são simples, e nada mostrou que eles precisem disso.
- **Um texto só para a regra dos IDs.**

## Decisão

**Os três consumers usam o comando do de Rattle,** o `IDS_SQL` de `rattle/consumer/src/statements.rt`. Ele foi o mais rápido dos três, por pouco: os tempos se sobrepõem. Só muda a forma do parâmetro, e entra `::text[]` onde o PostgreSQL precisa saber o tipo. Os outros comandos ficam como cada um escreveu.

**O texto é comparado por um teste em cada linguagem,** que lê o arquivo em Rattle. Ele não conta os espaços, a forma do parâmetro e o `::text[]`.

## Consequências

- Para este comando, esta decisão substitui a escolha da decisão 56 de não copiar o SQL e de não comparar o texto dele.
- **Um erro neste comando agora está nos três,** e a comparação dos consumers não o vê. O que ainda o vê não vem de nenhum consumer: as tabelas de `testdata/records-v1.json`, e um modelo simples e sem SQL, em 150 históricos aleatórios.
- Uma mudança neste comando é feita nos três consumers no mesmo pull request, ou o teste falha.
- No Python, um teste conta as linhas lidas, por um índice ou não, a partir de três começos: uma tabela nova, uma vazia depois do `VACUUM`, e uma com 1 linha depois do `ANALYZE`. Com o comando de antes, o terceiro falha.
- Os outros comandos dos três fazem o mesmo. Só o Rattle transforma os inteiros em decimais dentro do SQL ([plano](../plan.pt-BR.md#um-ensaio-da-fase-7)).
