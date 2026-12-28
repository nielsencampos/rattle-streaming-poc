# 35. Um sinal não interrompe a transação, e uma pergunta é um SELECT

[English](0035-a-signal-does-not-stop-a-save.md) · **Português (Brasil)** · [Español (Latinoamérica)](0035-a-signal-does-not-stop-a-save.es-419.md)

**Aceita**, em 25/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A biblioteca do socket termina qualquer espera quando chega um sinal, como diz a [decisão 24](0024-how-the-bytes-of-a-message-move.pt-BR.md). O cliente Kafka quer isso: o que ele estava lendo pode ser lido de novo. Uma transação é diferente. Se o SIGTERM chega enquanto o `COMMIT` espera a resposta, parar ali dá "não se sabe", para uma transação que terminaria em poucos milissegundos.

"Não se sabe" custa mais do que parecia. Perguntamos uma vez a um PostgreSQL 19 real: um cliente saiu enquanto o seu `COMMIT` esperava um servidor reserva. O servidor continuou, e uma conexão nova ainda leu o offset **antigo**. Então ler o offset de novo não basta para saber.

Havia também uma brecha, que a revisão da sessão encontrou. Uma pergunta vai fora de uma transação, então um `INSERT` enviado como pergunta é salvo na hora, sem o offset.

## Opções

Para o sinal:

- **Parar na hora,** como o cliente Kafka. O programa sai antes, e "não se sabe" vira algo comum.
- **Parar só antes do `COMMIT`.** Nada se perde, mas o lote é refeito, e há mais um caso para provar.
- **Terminar, com o tempo limite do `save`.**

Para a pergunta:

- **Confiar no programa,** como estava.
- **`BEGIN READ ONLY` em volta dela.** O PostgreSQL recusa um `INSERT` ali, com o erro `25006`. Custa mais mensagens a cada pergunta.
- **Declarar a pergunta quando a conexão abre,** e aceitar só um `SELECT`.

## Decisão

**O `save` não ouve sinais.** Ele termina com a transação, ou com o seu tempo limite. O `open` e o `read` ainda param na hora. O programa vê o sinal no próximo passo, já que nada o consumiu. A despedida também não ouve, e espera no máximo 1 segundo.

**A pergunta é entregue ao `open`, e tem de começar com `SELECT`.** O `read` só pode fazer essa. Desde a [decisão 67](0067-many-questions-by-their-names.pt-BR.md), pode haver várias, escolhidas pelo nome, e cada uma ainda tem de começar com `SELECT`.

## Consequências

- O tempo limite do `save` tem de ser menor que o tempo que o `docker stop` dá, que é de 10 segundos por padrão. Depois disso o programa é morto, e o fim volta a ser desconhecido.
- Depois de "não se sabe", o programa lê o offset de novo, e o próximo lote ainda pode ser recusado. O que protege os dados é que o offset só muda a partir do valor que foi lido: `UPDATE … WHERE next = <esse valor>`. O PostgreSQL então aceita só uma das duas transações. A Fase 5 tem de escrever assim.
- O `save` ignora o sinal dando ao `poll` um descritor −1, que o Linux ignora. Provado: que toda espera do `save` o entrega. Suposto, e testado: que o Linux de fato o ignora.
- Um `SELECT` ainda pode escrever: ele pode chamar uma função que escreve, e `SELECT … INTO` cria uma tabela. Nenhuma prova recusa isso. Um teste com um PostgreSQL real mostra essa brecha, para ninguém se esquecer dela.
