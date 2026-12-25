# 34. Só o nosso COMMIT termina a transação

[English](0034-only-our-commit-ends-the-transaction.md) · **Português (Brasil)** · [Español (Latinoamérica)](0034-only-our-commit-ends-the-transaction.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A [decisão 28](0028-commit-goes-alone.pt-BR.md) diz que só a biblioteca escreve `BEGIN` e `COMMIT`, e que um erro depois do `COMMIT` quer dizer "não salvo". Antes de escrever a sessão, perguntamos sobre os dois a um PostgreSQL 19 real, uma vez cada:

| O que acontece | O que o PostgreSQL faz |
|---|---|
| Os comandos do próprio programa são `COMMIT` e depois `BEGIN` | Uma parte das linhas é salva, e a transação parece aberta, como se nada tivesse acontecido |
| Dois comandos em um texto só | Erro `42601` |
| `COMMIT` em uma função ou em um procedimento, com uma transação aberta | Erro `2D000` |
| Uma regra que só é conferida no `COMMIT` falha | Erro `23505` de severidade `ERROR`, e nada é salvo |
| O processo é parado enquanto o `COMMIT` espera um servidor reserva | Só um aviso, depois a conexão fecha, e **a linha está lá** |

A primeira linha quebra a promessa em silêncio. A última mostra que um servidor pode parar com a transação salva sem o cliente ficar sabendo.

## Opções

- **Procurar `COMMIT` no SQL e recusar.** Ele tem outros nomes: `END`, `ROLLBACK`, `ABORT`, `PREPARE TRANSACTION`. Uma lista do que é errado sempre pode esquecer um.
- **Aceitar só os comandos de que este projeto precisa,** pela primeira palavra.
- **Confiar em quem escreve o SQL.** Nada para escrever, e nada para provar.

Para o fim: acreditar em qualquer erro depois do `COMMIT`, ou só nos que o PostgreSQL dá enquanto ainda funciona.

## Decisão

**Um comando do programa tem de começar com `INSERT`, `UPDATE`, `DELETE`, `SELECT` ou `WITH`,** em maiúsculas ou não, sem nada antes. Qualquer outro é recusado antes de algo ser enviado.

**Depois que o `COMMIT` foi enviado, só um erro de severidade `ERROR` quer dizer "não salvo".** Com `FATAL` ou `PANIC`, o servidor encerra a conexão ou para de vez, e o fim é "não se sabe".

## Consequências

- `CREATE`, `SET`, `MERGE` e um comentário antes do comando são recusados. As tabelas vêm das migrações, então nada aqui precisa deles.
- "Não se sabe" custa mais uma leitura do offset, e nunca está errado. Um "não salvo" dito por engano mandaria o mesmo lote de novo.
- Provado: que nenhum outro comando é enviado, quando o `COMMIT` vai, e o que cada fim quer dizer, com qualquer sequência de mensagens. Suposto: que comandos com essas cinco palavras nunca terminam uma transação, o que a tabela acima só testou.
- O `PANIC` pode vir com a transação já no disco: sabemos disso pelo modo como o PostgreSQL funciona. Ele não foi provocado aqui.
