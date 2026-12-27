# 61. O que o programa leva para a próxima parte

[English](0061-what-the-program-carries-to-the-next-part.md) · **Português (Brasil)** · [Español (Latinoamérica)](0061-what-the-program-carries-to-the-next-part.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

As peças do consumer em Rattle foram provadas uma a uma: como uma parte é cortada, como é salva ([59](0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md)), o que um offset significa e o que o cliente do Kafka ouve ([57](0057-the-database-and-the-client-have-two-offsets.pt-BR.md)). Nada ainda dizia que o programa junta tudo direito. Ele poderia ler um offset e decidir com outro, ou dizer ao cliente que há mais registros salvos do que há.

## Opções

- **Deixar o programa para os testes.** Ele é curto, mas os erros deste lugar perdem registros.
- **Provar o programa inteiro,** com cada linha do log. A especificação repetiria o código.
- **Provar o caminho do offset,** do que o PostgreSQL respondeu até o que o cliente ouve, e testar o resto.

## Decisão

**O caminho do offset está provado.** Entre duas partes, o programa leva a conexão e o offset que o banco tem. O contrato dele diz, sobre as chamadas ao sistema:

- Cada tentativa recebe a conexão e o offset que a anterior deixou, e os próximos registros, em ordem. Só uma resposta do PostgreSQL muda o offset, ou a conta do que está salvo.
- O que o cliente ouve é o que `saved_up_to` dá para essa conta.
- Depois de uma parte que salvou algo, só há outra se o Linux foi perguntado sobre os sinais, e não mostrou nenhum. Um erro do `poll` conta como nenhum: a próxima consulta vê o sinal.
- A entrega seguinte começa com a conexão e o offset que a última deixou. A primeira começa com os da leitura do começo.
- Um registro só conta como já salvo se for o primeiro, e o mesmo que o banco tem: o mesmo offset, o mesmo tempo e a mesma chave.

**"Não se sabe" é tentado de novo na hora,** o que lê o offset primeiro. Na segunda vez seguida, o cliente espera, como depois de qualquer outra falha que passa.

**A espera de `trying again` é a do cliente.** O programa guarda o motivo, e só escreve a linha quando o cliente diz quanto vai esperar. Depois de um sinal não há linha, porque não há outra tentativa.

**Se o PostgreSQL estiver fora do ar quando o programa começa,** ainda não há cliente. O programa espera sozinho: 1 segundo, e depois o dobro a cada vez, até 30.

**Um registro de antes do offset do banco** para o programa, com a frase de um registro fora de ordem. O contrato do cliente não exclui isso de um jeito que a nossa prova possa usar. Por isso o código confere, e nada é salvo por cima do que já está lá.

**O programa sai com o código 1** se a saída de erros estiver fechada, ou se ele não conseguir ouvir os sinais. Sem a primeira verificação, uma conexão poderia ganhar o número 2, e as linhas do log iriam para o PostgreSQL.

## Onde os três consumers diferem

| Caso | Rattle | Python | Go | Como se sabe |
|---|---|---|---|---|
| Um registro de antes do offset | Para com `Kafka: a record is out of order at offset N`, código 0 | Para com `Kafka: offset N came after M`, código 0 | Igual ao Python | Pelo código: um Kafka real não faz isso |
| A saída de erros está fechada | Sai na hora com o código 1, e não salva nada | Segue sem log, e sai com o código 0 depois do SIGTERM | Igual ao Python | Os três foram rodados, uma vez cada |
| Os sinais não podem ser ouvidos | Sai com o código 1 | Nada foi achado para isso | Nada foi achado para isso | Pelo código: ninguém forçou essa falha |
| A resposta de um `COMMIT` se perde | Tenta de novo na hora, sem linha no log. Só escreve `trying again` e espera na segunda vez seguida | Escreve `trying again` e espera 1 s já na primeira vez | Igual ao Python | O de Rattle e o de Python foram rodados. O de Go vem do código |

- **O registro:** o de Rattle o compara com o offset do banco, e os outros dois, com a posição do leitor deles.
- **A saída de erros:** o de Rattle para, e os outros dois seguem sem log. Nos dois, `/dev/null` ficou no lugar dela, então nenhuma conexão ganha o número 2, que é o que a [decisão 45](0045-one-line-that-may-be-lost.pt-BR.md) quer. A [decisão 51](0051-how-go-sees-postgresql.pt-BR.md) já dizia isso do Go.
- **Os sinais:** o de Rattle abre um descritor para eles, o que pode falhar. O código dos outros dois não abre nenhum.
- **A resposta perdida:** o log do Rattle não mostra a primeira, então uma parte que ficou em dúvida só uma vez parece igual a qualquer outra.

Eles continuam diferentes: nada muda em Python nem em Go.

## Consequências

- O contrato do `save` do cliente não tem lugar para a conexão e o offset. Por isso, todo o trabalho está em funções nossas, com contratos que os têm, e `save` e `report` só chamam uma cada. Nada prova que eles só fazem isso, nem que o programa passa adiante o que leu no começo: são três linhas. Um teste vê um erro em cada uma: sem falha, o programa abre só uma conexão.
- Com a decisão 59, nenhum registro é dado por salvo sem uma resposta do PostgreSQL, da primeira parte à última. A única exceção é o registro salvo antes de o programa começar ([41](0041-the-consumer-recognizes-the-log.pt-BR.md)).
- Não está provado, mas testado: que linhas vão para o log e quando, as esperas do começo, e como o programa termina.
- O que o Linux diz dos sinais só é olhado entre duas partes. A parte que está sendo salva termina antes ([35](0035-a-signal-does-not-stop-a-save.pt-BR.md)).
