# 72. Quando o servidor MCP em Rattle sai

[English](0072-when-the-mcp-server-in-rattle-leaves.md) · **Português (Brasil)** · [Español (Latinoamérica)](0072-when-the-mcp-server-in-rattle-leaves.es-419.md)

**Aceita**, em 28/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

O assistente inicia o servidor, e o encerra fechando a entrada dele, ou com um sinal. O servidor em Rattle tem uma thread só, e responde uma linha por vez. Enquanto espera pelo PostgreSQL, ou por alguém que leia a sua saída, ele não lê a entrada, então não veria o fim. O cliente do PostgreSQL termina uma espera quando um descritor fica pronto, e só um ([decisão 35](0035-a-signal-does-not-stop-a-save.pt-BR.md)).

## Opções

- **Ver o fim só depois da pergunta.** É simples, mas um assistente fechado poderia deixar um servidor para trás por até 30 segundos, com uma das 5 conexões do `tremor_mcp`.
- **Uma segunda thread,** que lê a entrada. A prova teria de ser sobre duas threads.
- **Um descritor `epoll`,** que o Linux deixa pronto quando veio um sinal, ou quando ninguém mais pode escrever na entrada.

## Decisão

**A terceira.** O cliente recebe o descritor `epoll` no lugar do descritor dos sinais, e não muda. Se as duas coisas aconteceram, o sinal ganha, e o log diz isso.

**O que chegou antes do fim é respondido em ordem, até a primeira pergunta ao PostgreSQL.** Aí o servidor sai, sem perguntar: ninguém espera pela resposta. Uma última linha sem quebra de linha também é uma linha.

**Um arquivo é diferente.** O `epoll` não consegue vigiá-lo, e ele não tem quem escreva nele para perder. Então todas as suas linhas são respondidas, também as perguntas.

**Quando ninguém lê a saída,** uma escrita espera por espaço, com no máximo 4.096 bytes por vez:

| O que acontece | O que o servidor faz |
|---|---|
| Vem um sinal | Sai na hora |
| A entrada continua aberta | Espera, sem limite. O assistente está lá, e só está lento |
| A entrada terminou | Espera até 5 vezes, 1 segundo cada. Cada pedaço que sai recomeça a conta. Depois disso, sai com o código 0 |
| Quem lia foi embora | Sai na hora, com o código 0 e `stopped: the input ended` |

Então, depois do fim da entrada, ele nunca fica preso para sempre: cada pedaço espera no máximo 5 segundos, e as respostas que faltam são um número fixo de pedaços. Isso vale para pipes e sockets, que os assistentes usam. Um terminal que ninguém lê pode dizer que tem lugar e depois segurar a escrita, sem fim, e o servidor não vê nem um `SIGTERM`.

**Sem nenhuma linha no log, ele sai com o código 1** se o descritor 0, 1 ou 2 estiver fechado quando ele inicia. O próximo que ele abrisse ganharia esse número, e uma resposta poderia ir para o PostgreSQL. É igual se o Linux recusar os sinais ou o `epoll`, ou se o contrato dentro do programa estiver errado.

## Consequências

- Um `ping` espera pela pergunta que veio antes dele: até 30 segundos, se a conexão abrir devagar e cair, duas vezes.
- O `Ctrl+D` em um terminal só é visto depois da pergunta. Fechar o terminal é visto na hora.
- Provado, para todas as chamadas de sistema do processo: cada pergunta ao PostgreSQL vem de uma linha da entrada que é uma chamada boa de uma ferramenta, com argumentos bons. Ela vai no máximo duas vezes, e a segunda só se a conexão caiu. Cada resposta sai inteira antes de a próxima linha ser tratada, menos a última. Depois de um erro do cliente não sobra conexão, e a que existe no fim fecha uma vez.
- Só testado, pelo `scripts/check_mcp.py`: os tempos, os códigos de saída, qual linha do log sai, e que o servidor sai. Um programa que nunca termina passaria na prova.
- A conexão prepara as oito perguntas quando abre, como o cliente faz. Então uma tabela que falta dá o erro em todas as perguntas.
