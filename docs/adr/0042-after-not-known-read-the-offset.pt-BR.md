# 42. Depois de "não se sabe", o offset é lido primeiro

[English](0042-after-not-known-read-the-offset.md) · **Português (Brasil)** · [Español (Latinoamérica)](0042-after-not-known-read-the-offset.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O `save` pode terminar em "não se sabe": o `COMMIT` pode ter saído, e nenhuma resposta veio. A [decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md) diz o que protege os dados, que é o `WHERE` com o offset já lido. Ela não diz o que a função responde ao cliente do Kafka, que só conhece `Saved`, `TryAgain` e `Stop`.

Há mais um caso. O primeiro `COMMIT` ainda pode estar esperando. A conexão nova lê o offset antigo, tenta a mesma parte de novo, e então muda 0 linhas, porque a primeira terminou nesse meio-tempo. Isso não é um erro, e não há mais ninguém ali.

## Opções

- **Parar, e deixar o próximo início ler o offset.** Cada conexão perdida em um mau momento pararia o serviço.
- **Tentar a parte de novo na hora.** O `WHERE` protege os dados, mas a função nunca saberia que a parte está salva.
- **Ler o offset, e decidir por ele.**

## Decisão

Depois de "não se sabe", e também quando o comando do offset muda 0 linhas, a função abre uma conexão nova e lê o offset antes de qualquer outra coisa:

| O offset no banco | O que quer dizer | O que a função faz |
|---|---|---|
| O de depois da parte | A parte está salva | Segue |
| O de antes da parte | Não está salva, ou ainda não | Tenta de novo |
| Dentro da parte | Os records antes dele estão salvos | Segue dali |
| Qualquer outro | Outro programa muda o offset | Para, com um erro |

Se não consegue ler, ela responde `TryAgain`, e a próxima chamada começa por essa mesma leitura. Para a primeira parte de todas, "antes" é não haver nenhuma linha ali. Se a linha aparece mesmo assim, com exatamente o offset do primeiro record dessa parte, nada da parte está salvo: a função segue dali.

Os outros fins seguem a [decisão 30](0030-which-errors-of-postgresql-pass.pt-BR.md): uma conexão perdida, um limite de tempo ou um erro que passa dá `TryAgain`, e qualquer outro dá `Stop`.

## Consequências

- Se outro consumer salvou a mesma parte, a função diz que ela está salva. É verdade: os records estão lá, uma vez.
- O offset pode estar dentro da parte depois de um reinício. O programa é morto enquanto o `COMMIT` dele espera, o novo lê o offset antigo, e recebe do Kafka mais records do que o primeiro tinha. Então o primeiro `COMMIT` termina. Parar ali pararia o serviço de vez, sem mais ninguém envolvido. Isto veio da leitura das regras. Em 2026-12-27 foi executado, com o programa e servidores reais, e ele continuou dali: o `scripts/check_outages.py` faz isso toda vez, na primeira parte de todas, em uma sem registros recusados e em uma com eles.
- O [plano](../plan.pt-BR.md) diz que o consumer para se o offset não é o que ele confirmou. Esta decisão diz quando isso acontece.
- Se dois consumers rodam juntos, cada um pode fazer o outro parar. É melhor do que dois que seguem sem saber.
- A provar: a função só diz que uma parte está salva depois de uma resposta do PostgreSQL que diz isso, ao `COMMIT` ou à leitura do offset.
- Esta decisão pedia um teste que tira o `WHERE` e vê o mesmo evento duas vezes. **Corrigido em 2026-12-27:** ninguém vê isso. No reinício acima, o programa novo espera pelas linhas do antigo. Depois ele grava os mesmos eventos, e uma versão que já está lá não muda nada. Uma recusa que já está lá desfaz a parte antes do comando do offset. Então as tabelas e o log ficam iguais sem o `WHERE`, e só o número de conexões mostra o erro: o programa certo abre outra para ler o offset. O `WHERE` continua necessário, para quando outra pessoa move o offset. Sem o `WHERE`, o programa grava o dele por cima e diz que a parte está salva. Com ele, o comando muda 0 linhas, e o programa lê o offset e para. O `scripts/check_try.py` vê essa diferença.
- A [decisão 47](0047-a-row-that-is-already-there.pt-BR.md) corrige esta: antes do comando do offset, uma recusa que já existe daria um erro que para o consumer. A linha do primeiro offset também.
- A [decisão 59](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) diz como o programa faz essa leitura, e quanto ela pode demorar. O `COMMIT` que termina no meio de uma parte foi testado ali.
