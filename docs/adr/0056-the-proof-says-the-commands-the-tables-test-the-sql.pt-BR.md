# 56. A prova diz quais comandos uma parte tem, e as tabelas testam o SQL

[English](0056-the-proof-says-the-commands-the-tables-test-the-sql.md) · **Português (Brasil)** · [Español (Latinoamérica)](0056-the-proof-says-the-commands-the-tables-test-the-sql.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O consumer em Rattle transforma uma parte do tópico nos comandos de uma transação. As regras estão nas decisões [5](0005-the-offset-lives-with-the-data.pt-BR.md), [40](0040-a-large-response-is-saved-in-parts.pt-BR.md), [43](0043-an-old-id-points-to-the-current-one.pt-BR.md) e [47](0047-a-row-that-is-already-there.pt-BR.md). Uma prova consegue falar dos comandos e dos valores deles, mas não do que o PostgreSQL faz com um texto de SQL. E foi no SQL que os consumers em Python e Go tiveram os erros mais lentos ([48](0048-how-python-sees-time-and-errors.pt-BR.md) e [51](0051-how-go-sees-postgresql.pt-BR.md)).

## Opções

- **Copiar o SQL do Python ou do Go.** Um erro em um estaria em todos, e a comparação não o veria.
- **Um teste que compara os textos do SQL.** Dois textos diferentes podem fazer o mesmo, e o que importa é o que fica nas tabelas.
- **Um modelo do PostgreSQL na prova.** Muito mais para escrever e para confiar do que os seis comandos.
- **SQL escrito de novo a partir dos textos, comandos com prova, e tabelas testadas com um PostgreSQL de verdade.**

## Decisão

`rattle/consumer` não faz IO. `read` pergunta ao validador o que fazer com um registro, `rows` dá os comandos de uma parte, e `STATEMENTS` tem os seis textos de SQL, escritos a partir das decisões e do [modelo de dados](../data-model.pt-BR.md), sem olhar os do Python e do Go.

- **Um evento** tem três comandos: o terremoto, se for mais novo, a versão e a regra dos IDs. **Uma recusa** tem um, que precisa adicionar exatamente 1 linha. Um registro sem valor é recusado com um `payload` de 0 bytes, e não com um nulo.
- **O offset** é o último comando, e precisa mudar exatamente 1 linha. Ele é sempre o do último registro da parte mais 1. Se o último registro não tem hora ou chave, um nulo vai no lugar dela.
- **Os registros de uma parte vêm em ordem,** e quem chama `rows` tem de provar isso: o primeiro offset não é menor que o do banco, e cada um dos outros é maior que o anterior. Pode haver lacunas. `rows` não os ordena nem procura o maior offset, porque isso esconderia um erro.
- **Os números vão como inteiros,** como na mensagem, e o SQL os transforma em decimais. Os IDs vão como um só `text[]` em binário.
- **As linhas são buscadas por arrays,** e não por `join`, e nada diz `IS NOT NULL` sobre `superseded_by`.

## Consequências

- Provado: cada registro tem todos os seus comandos na parte, em ordem; um comando que grava um terremoto sempre tem os valores de um evento dentro de todos os limites; o offset é o último comando, e nenhum outro é do offset; os valores são os do registro, com as horas em microssegundos desde 2000, e nenhuma conta estoura. Um registro de versão desconhecida nunca entra em uma parte.
- Da ordem, está provado que nenhum registro está duas vezes em uma parte, e que o novo offset é maior que o que está lá. Se o contrato do cliente Kafka não der a ordem, o programa do consumer tem de conferir, e parar com um erro claro.
- A [decisão 58](0058-one-command-for-the-rule-of-the-ids.pt-BR.md) muda isto para o comando dos IDs: os três consumers usam o mesmo texto, o de Rattle, e testes o comparam.
- O SQL é fixo, em constantes do programa. O que vem do Kafka só está nos valores.
- Não provado: o que o PostgreSQL faz com o SQL, e para qual coluna vai cada `$`. O texto do motivo de uma recusa também não está provado, só testado. Com `occurred_at` e `updated_at` trocados no SQL, a prova aceita. `scripts/check_sql.py` vê, com um PostgreSQL 19 de verdade: as tabelas de `testdata/records-v1.json` em partes de 1, 7 e 1.000 registros, 150 históricos aleatórios dos IDs, em um banco que ordena os textos de outro jeito, as partes que têm de ser desfeitas, e quantas linhas cada evento lê, também em tabelas que cresceram depois que os planos foram feitos.
- O CI não tem o compilador de Rattle, então um programa de teste em Python roda lá esses mesmos casos, com o SQL que ele lê do arquivo em Rattle.
- `rattle/consumer/keeper` é um programa só para esses testes. Ler o Kafka, ler o offset, tentar de novo e o log vêm com o programa do consumer.
