# 24. Como os bytes de uma mensagem saem e chegam

[English](0024-how-the-bytes-of-a-message-move.md) · **Português (Brasil)** · [Español (Latinoamérica)](0024-how-the-bytes-of-a-message-move.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Uma chamada ao Linux pode levar ou trazer só uma parte da mensagem. No meio do caminho, o servidor pode ficar em silêncio, fechar ou mandar um byte de cada vez, e pode chegar o SIGTERM. A [decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md) dá a cada pedido um só limite de tempo, e diz que uma conexão perdida é tentada de novo. Ela não diz quais erros do Linux são uma conexão perdida.

## Opções

- **A espera:** um limite de tempo no socket, que recomeça a cada byte e não vê um sinal; ou `poll` antes de chamadas que nunca esperam.
- **Um erro do Linux:** conectar sempre de novo, o que esconde para sempre um defeito nosso; ou só para uma lista de erros.
- **Cada leitura:** 4 KiB, 64 KiB ou 1 MiB por vez.

## Decisão

**Cada volta** lê o relógio, espera com o `poll` pelo socket e por um sinal ao mesmo tempo, e move bytes com uma chamada que nunca espera. Um envio leva tudo o que falta da mensagem. O `MSG_NOSIGNAL` faz de uma conexão fechada um erro, e não um SIGPIPE.

**O limite de tempo** é um momento só, calculado uma vez para o pedido e a resposta inteira. O relógio é o `CLOCK_MONOTONIC`, que não anda quando alguém acerta a hora do computador. O `poll` conta em milissegundos, então o que falta é arredondado para cima: o último milissegundo é uma espera de 1 ms, e não muitas de 0. As duas leituras do relógio deixam de fora a parte menor que um milissegundo, então o limite pode acabar até 1 ms antes, ou a espera menos de 1 ms depois dele, mais o tempo que o Linux leva para acordar o programa. Uma espera é cortada em 2.147.483.647 ms, ou 24 dias, porque o `poll` trata um número maior como negativo, e espera para sempre.

**O que o `poll` responde.** Nenhuma resposta leva a esperar de novo sem nada ter mudado:

| Resposta | O que o cliente faz |
|---|---|
| Um sinal | Sai, antes de qualquer outro byte. O sinal não é consumido: continua lá para o programa |
| O socket está pronto | Move bytes |
| `POLLERR` ou `POLLHUP`, que vêm sem ninguém pedir | Tenta mover os bytes, e o erro dessa chamada diz o motivo. Se o Linux então disser "não está pronto", é uma conexão perdida |
| `POLLNVAL`, um descritor inválido, ou uma resposta sem nada | Para |
| Nada nesse tempo | Lê o relógio outra vez |

**O que um erro do Linux quer dizer:**

| Erros | O que o cliente faz |
|---|---|
| `EINTR` (4), e `EAGAIN` (11) depois de um socket que estava pronto | Outra volta, com o mesmo limite |
| `ENOMEM` (12), `EPIPE` (32), `ENETDOWN` (100), `ENETUNREACH` (101), `ENETRESET` (102), `ECONNABORTED` (103), `ECONNRESET` (104), `ENOBUFS` (105), `ETIMEDOUT` (110), `ECONNREFUSED` (111), `EHOSTDOWN` (112), `EHOSTUNREACH` (113) | Conecta de novo. `ENOMEM` e `ENOBUFS` são falta de memória no Linux, que pode passar |
| Qualquer outro, como `EBADF` (9) e `EINVAL` (22) | Para, porque é um defeito nosso |

**O tamanho** de uma resposta vai de 4 até o limite da [decisão 20](0020-a-limit-on-each-response.pt-BR.md). Qualquer outro para o cliente antes de pedir mais um byte. O cliente do próprio Kafka aceita de 0 a 3, mas toda resposta tem os 4 bytes do `correlation_id`.

**Cada leitura** pede o que falta, até 65.536 bytes. Para 100 MiB nesta máquina, a mediana de 5 vezes:

| Pedido por vez | Tempo | Voltas |
|---|---|---|
| 4 KiB | 79 ms | 25.870 |
| 16 KiB | 41 ms | 6.607 |
| 64 KiB | 15 ms | 1.685 |
| 256 KiB | 15 ms | 1.443 |
| 1 MiB | 14 ms | 1.383 |

Mais do que 64 KiB não traz ganho, e o buffer fica na pilha.

## Consequências

- Depois de qualquer erro, a conexão pode ter uma parte de uma mensagem, e não pode ser usada de novo. Por enquanto, só o texto das funções diz isso. O pull request 4 faz disso um tipo: a função recebe a conexão, só a devolve quando dá certo, e a fecha quando há erro.
- O `ask` não olha o `correlation_id`. As regras do Fetch já olham, e o pull request 4 faz isso para os outros pedidos.
- Um erro que não está na lista para um cliente saudável. É intencional: ele aparece, e a lista pode crescer.
- Os descritores entram como números. Nada prova que são os certos, só os testes.
- Que o relógio nunca volta, e o que o Linux quer dizer com cada resposta, são suposições.
- A [decisão 25](0025-how-a-connection-opens-and-closes.pt-BR.md) é esse tipo, e acrescenta dois erros à lista das conexões perdidas: `ENFILE` (23) e `EADDRNOTAVAIL` (99).
