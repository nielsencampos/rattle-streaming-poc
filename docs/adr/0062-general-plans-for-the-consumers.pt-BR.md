# 62. Planos gerais para os consumers, para a comparação

[English](0062-general-plans-for-the-consumers.md) · **Português (Brasil)** · [Español (Latinoamérica)](0062-general-plans-for-the-consumers.es-419.md)

**Aceita**, em 27/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O PostgreSQL pode guardar um plano geral para um comando preparado, ou fazer um plano novo para os valores de cada chamada. Depois que ele analisa as tabelas sozinho, faz um plano novo em quase toda chamada do comando dos IDs. Isso demora mais que executar o comando. Os três consumers preparam esse comando, e os três têm o problema.

Isso foi medido no mini PC, um programa de cada vez, três vezes cada, com o `plan_cache_mode` como estava e com `force_generic_plan`. São registros por segundo, a mediana de três rodadas:

| Carga | Planos | Rattle | Python | Go |
|---|---|---|---|---|
| 300.000 registros, tabelas vazias | Como antes | 2.279 | 2.304 | 2.393 |
| 300.000 registros, tabelas vazias | Gerais | 3.462 | 3.380 | 3.651 |
| 64.001 registros, com 300.000 já gravados | Como antes | 2.017 | 1.914 | 2.079 |
| 64.001 registros, com 300.000 já gravados | Gerais | 3.475 | 3.307 | 3.661 |

Os planos novos tiram de 32% a 34% da velocidade na carga longa, e 42% ou 43% com as tabelas cheias. O PostgreSQL leu 3,43 linhas por registro em todas as rodadas, então o plano geral não é mais rápido por ler mais. O [diário](../journal/phase-5.pt-BR.md#o-degrau-nos-três-consumers) tem o resto.

**Isso não importa no uso real.** Com uns 250 eventos por dia, é cerca de 0,05 segundo por dia. Isso é uma conta, não uma medição. Importa na Fase 7, que compara os três programas com uma carga longa: cerca de um terço da velocidade iria para os planos do PostgreSQL.

## Opções

- **Não mudar nada, e só documentar.** Basta para o uso real. Mas a Fase 7 mediria sobretudo o PostgreSQL fazendo planos.
- **Uma migration.** As migrations rodam como `tremor_owner`, e o PostgreSQL não o deixa mudar outro usuário. Ele só pode usar `ALTER DATABASE`, que vale para todos. O usuário dos servidores MCP também teria planos gerais, para consultas que ainda não existem.
- **Cada programa pede isso, ao se conectar,** como faz com `enable_seqscan` ([decisão 55](0055-the-client-asks-not-to-read-whole-tables.pt-BR.md)). Em Rattle, isso muda a especificação, as provas e os bytes capturados, para um ganho que o uso real não sente.
- **Uma linha em `create-users.sql`,** que o superusuário roda quando o banco é criado. O arquivo já tem configurações para o `tremor_mcp`.

## Decisão

**O usuário `tremor_consumer` tem `plan_cache_mode = force_generic_plan`,** a partir de `docker/postgres/create-users.sql`. Nenhum programa, migration ou especificação muda.

**O `ALTER ROLE` serve aqui, e não servia na decisão 55.** As duas configurações são sobre planos, mas o que acontece sem cada uma é diferente:

| Se faltar | O que acontece |
|---|---|
| `enable_seqscan = off` | O PostgreSQL pode guardar um plano que lê a tabela inteira para cada evento. Um teste sem ela leu 8.004.000 linhas para 2.000 eventos, e piora quando a tabela cresce |
| `plan_cache_mode = force_generic_plan` | O PostgreSQL lê as mesmas 3,43 linhas por registro, e gasta mais tempo com planos. Uma parte leva uns 480 ms, e não 280, e não piora quando a tabela cresce |

Então o consumer precisa da primeira para funcionar bem em qualquer banco, e cada programa a pede no próprio código. A segunda só torna uma comparação justa. Ela pode ficar no banco, onde uma linha serve aos três programas, e onde a Fase 7 pode conferir. Nos dois casos, o que fica salvo é o mesmo.

**A Fase 7 e o ensaio dela conferem isso antes de medir.** Eles perguntam `SHOW plan_cache_mode` em uma conexão do `tremor_consumer`, e param se a resposta não for `force_generic_plan`. Usam cargas longas, e dizem se a espera no fim do tópico entra na conta.

## Consequências

- **Um risco para um comando novo.** A configuração vale para todo comando do consumer, também para os que ainda não existem. Um plano geral não olha os valores, então pode ser ruim para um comando cujo melhor plano depende deles. Quem acrescentar um comando tem que contar as linhas que ele lê, com as tabelas cheias.
- **Um banco que já existe não muda,** já que o arquivo só roda quando o volume está vazio. O [modelo de dados](../data-model.pt-BR.md#quem-pode-fazer-o-quê) tem o comando para ele, e o de conferir.
- Um teste pergunta a cada um dos três usuários: só o `tremor_consumer` tem a configuração.
- **Não conferido naquela data:** uma carga só de terremotos reais, mais de 364.001 registros, e os contêineres com 2 CPUs da Fase 7. Quase todos os outros IDs desta carga são inventados. O [ensaio da Fase 7](../journal/phase-5.pt-BR.md#o-ensaio-da-fase-7-com-o-catálogo-inteiro) fez os três depois.
