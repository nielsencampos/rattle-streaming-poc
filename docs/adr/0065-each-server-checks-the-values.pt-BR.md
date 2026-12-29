# 65. Cada servidor confere os valores, e os decimais são textos

[English](0065-each-server-checks-the-values.md) · **Português (Brasil)** · [Español (Latinoamérica)](0065-each-server-checks-the-values.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

As bibliotecas do MCP para Python e Go sabem conferir os valores com o schema da tool. Elas não concordam. A do Python aceitou o texto `"3"` como número, e as duas aceitaram `3.0` como inteiro. Os erros delas têm palavras diferentes, e podem repetir o que chegou.

Um número do JSON já é um problema por si só. O Python lê `5.1` como ponto flutuante antes de o nosso código o ver, então o que foi escrito já se perdeu.

## Opções

- **Deixar as bibliotecas conferirem.** Os três servidores responderiam de jeitos diferentes.
- **Cada servidor confere, e os decimais são números do JSON.** Os três teriam de concordar no arredondamento.
- **Cada servidor confere, e os decimais são textos.**

## Decisão

**Cada servidor confere todos os valores por conta própria, pelas regras do [contrato](../mcp.pt-BR.md#o-que-cada-tool-recebe),** com a parte de baixo nível das bibliotecas, que entrega os valores como chegaram. O schema serve só para o assistente saber o que mandar.

**Latitude, longitude e magnitude chegam e saem como textos,** como `"7.40"`. O que o assistente lê é o que está na tabela, com todos os algarismos. `days` e `limit` são números do JSON, só com algarismos.

**Cada problema tem uma frase fixa.** Ela diz o nome do argumento e a regra, e nunca repete o valor. O primeiro problema, em uma ordem fixa, dá a frase.

## Consequências

- Um assistente que manda `4.5`, e não `"4.5"`, recebe um erro e tem de perguntar de novo. A frase mostra como. Ainda não se sabe com que frequência isso acontece: no [ensaio](../journal/phase-6.pt-BR.md#o-ensaio-com-um-assistente-de-ia), o assistente não mandou nenhum decimal.
- O `cases.json` tem os valores errados que os três têm de recusar, também SQL no lugar de uma data.
- Programas pequenos, feitos só para isso e jogados fora, mostraram que a parte de baixo nível das duas bibliotecas entrega os valores, e deixa o servidor escolher os erros.
- A provar em Rattle: só valores dentro dessas regras vão para o PostgreSQL.
