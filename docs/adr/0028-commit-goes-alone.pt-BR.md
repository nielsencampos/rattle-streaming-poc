# 28. O COMMIT vai sozinho, depois de todas as respostas

[English](0028-commit-goes-alone.md) · **Português (Brasil)** · [Español (Latinoamérica)](0028-commit-goes-alone.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 5](0005-the-offset-lives-with-the-data.pt-BR.md) põe os eventos e o offset em uma transação só, e promete que o `COMMIT` nunca é enviado antes da atualização do offset. Um PostgreSQL 19 real mostrou que a ordem não basta:

| O que acontece | O que o PostgreSQL responde |
|---|---|
| A atualização do offset encontra outro número lá | `UPDATE 0`, que não é um erro |
| `COMMIT` depois de um erro na transação | `ROLLBACK`, sem erro |
| `COMMIT` sem transação aberta | `COMMIT`, com um aviso |

Se o `COMMIT` vai na mesma ida que o resto, a primeira linha salva os eventos sem o offset deles.

## Opções

- **Tudo em uma ida.** É o mais rápido, e salva o primeiro caso da tabela.
- **Um SQL que falha quando nenhuma linha muda.** Uma ida só, mas a regra se esconde dentro de cada comando, e quem escreve o SQL tem de se lembrar dela.
- **O `COMMIT` em uma segunda ida.** Uma ida a mais por lote.
- **Quem escreve `BEGIN` e `COMMIT`:** o programa que usa a biblioteca, ou a biblioteca.

## Decisão

A biblioteca escreve `BEGIN` e `COMMIT`, e ninguém mais. O programa entrega os comandos dele e diz, para cada um, quantas linhas ele tem de mudar, ou que qualquer número serve. O offset pede exatamente 1.

O `COMMIT` vai sozinho, só depois que todas as respostas chegaram, sem erro, com o número de linhas que cada comando pediu e com a transação aberta.

**O fim é um de três:**

| Fim | Quando |
|---|---|
| Salvo | A transação estava aberta, e a resposta ao `COMMIT` foi `COMMIT` |
| Não salvo | Algo falhou antes de o `COMMIT` ser enviado, ou a resposta a ele foi um erro, ou `ROLLBACK` |
| Não se sabe | O `COMMIT` pode ter saído, e a conexão caiu antes da resposta |

Depois que o `COMMIT` foi enviado, a [decisão 34](0034-only-our-commit-ends-the-transaction.pt-BR.md) diz quais erros querem dizer "não salvo" e quais querem dizer "não se sabe".

Quando um erro ou o número de linhas impede de salvar, o cliente fecha a conexão, e o PostgreSQL desfaz a transação.

## Consequências

- Isto deixa mais forte a promessa da decisão 5: o `COMMIT` espera pelas respostas, e não só pela vez dele.
- "Não se sabe" não é um erro para esconder. O consumer da Fase 5 lê de novo o offset no banco, como diz o [plano](../plan.pt-BR.md). Só isso não basta, e a [decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md) diz o que protege os dados.
- Uma ida a mais leva menos de 1 ms nesta máquina.
- Uma falha custa uma conexão nova. Com um lote de cada vez, isso é mais barato do que mais um estado para provar.
- A provar: quando o `COMMIT` é enviado, e quando a biblioteca diz "salvo". Suposto: que o PostgreSQL guarda o que confirmou, e desfaz a transação de uma conexão fechada. Os testes vão mostrar os dois.
