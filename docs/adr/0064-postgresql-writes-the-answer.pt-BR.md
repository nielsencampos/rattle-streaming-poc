# 64. O PostgreSQL escreve a resposta

[English](0064-postgresql-writes-the-answer.md) · **Português (Brasil)** · [Español (Latinoamérica)](0064-postgresql-writes-the-answer.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Três servidores MCP respondem às mesmas perguntas, e o [plano](../plan.pt-BR.md#um-ensaio-dos-servidores-mcp) compara as respostas deles. Cada resposta é um texto JSON com datas, decimais e nomes de lugares. Cada linguagem escreve isso do seu jeito: o JSON do Go, por exemplo, sempre muda o caractere U+2028, e o do Python não. O de Rattle ainda teria de ler os decimais e as datas do PostgreSQL, e escrevê-los.

As consultas foram medidas com o catálogo inteiro do USGS, 4.762.990 eventos, em um contêiner com 4 núcleos. Não há índice por data nem por magnitude.

## Opções

- **Cada servidor lê as colunas e escreve o JSON.** Três programas podem diferir em cada detalhe, e o Rattle tem mais a provar.
- **Cada servidor tem o seu próprio SQL, e o PostgreSQL escreve o JSON.**
- **Os três mandam o mesmo SQL, e o PostgreSQL escreve o JSON.**
- **Um índice por data, e outro por magnitude,** para responder mais rápido.

## Decisão

**Os três mandam o mesmo SQL, o de `testdata/mcp-v1/queries/`, e o PostgreSQL responde com um texto só,** que vai para o assistente como veio. Cada programa tem o SQL no próprio código, e um teste o compara com o arquivo, como na [decisão 58](0058-one-command-for-the-rule-of-the-ids.pt-BR.md).

**Não há índice novo.** Estes são os tempos, em milissegundos, do SQL final:

| Pergunta | Sozinha | Cinco ao mesmo tempo, a mais lenta |
|---|---|---|
| Um evento, ou as suas revisões | menos de 2 | - |
| Busca em um mês | 145 | - |
| Busca em um ano | - | 1.120 |
| Busca em tudo | 700 | 4.490 |
| Os maiores de todos os tempos | 335 | 1.760 |
| Contagem por dia, em um ano | 155 | - |
| Contagem por magnitude, de todos os tempos | 525 | 3.740 |
| Registros recusados | 50 | - |
| Quão recentes são os dados | 230 | 1.590 |

O limite é de 5 segundos. Um índice deixaria algumas delas mais rápidas, e deixaria mais lento cada evento que o consumer salva.

**Três coisas no SQL estão lá para ela ser rápida.** O primeiro rascunho da busca levava 2 segundos. Com cinco delas de uma vez, o limite era ultrapassado:

- Um limite que chega como texto fica em um `SELECT` próprio, para o PostgreSQL lê-lo uma vez, e não em cada linha.
- A lista é `MATERIALIZED`. Ela é usada duas vezes, e o PostgreSQL rodava a busca inteira duas vezes.
- Só os IDs são postos em ordem. As outras colunas vêm depois.

**Cada consulta começa com `SELECT`,** porque o cliente em Rattle não aceita outra como pergunta ([decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md)). Um `WITH` fica dentro dele, onde o PostgreSQL recusa um que escreve.

Um `WITH` fora, antes do `SELECT`, seria mais fácil de ler, e dá as mesmas respostas no mesmo tempo. Mas o cliente teria de aceitar uma pergunta que começa com `WITH`, e uma dessas pode mudar linhas:

```sql
WITH changed AS (UPDATE earthquakes SET place = '' RETURNING *) SELECT * FROM changed
```

- **Para o `tremor_mcp`,** o PostgreSQL ainda a recusaria: esse usuário só pode ler.
- **Para o consumer em Rattle,** não. Ele usa o mesmo cliente, e o usuário dele pode inserir e atualizar. O que o cliente recusa é a única barreira ali.
- **Com ele dentro do `SELECT`,** o PostgreSQL recusa o `WITH` que escreve, para qualquer usuário.

O preço é um nível a mais de recuo. Isso não fecha tudo: um `SELECT` ainda pode chamar uma função que escreve (decisão 35).

## Consequências

- Os servidores não servem para conferir o SQL: um erro nele está nos três. O `cases.json` tem as respostas sobre linhas feitas para isso, e o ensaio compara com SQL escrito à parte.
- A parte do Rattle que escreve JSON continua necessária: o texto do PostgreSQL vai dentro de outro JSON, o do protocolo.
- Os exemplos também foram postos à prova: cada consulta foi quebrada em um ponto, 60 vezes ao todo, e as respostas do `cases.json` notaram todas.
- A provar em Rattle: o único SQL que sai é o que está escrito no programa, e os valores vão separados dele. O que o PostgreSQL responde é só testado.
- A busca em tudo, cinco de uma vez, fica perto do limite. Em uma máquina mais lenta ela pode passar, e aí o assistente recebe uma frase que pede menos.
- **Não verificado:** uma tabela em que o consumer está escrevendo, e dados que não estão na memória, com este SQL final. O mini PC foi verificado depois, no [ensaio](../journal/phase-6.pt-BR.md#o-ensaio-os-servidores-sem-ia).
