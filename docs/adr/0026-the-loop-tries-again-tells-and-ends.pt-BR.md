# 26. O loop tenta de novo, conta o que acontece e termina

[English](0026-the-loop-tries-again-tells-and-ends.md) · **Português (Brasil)** · [Español (Latinoamérica)](0026-the-loop-tries-again-tells-and-ends.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

As decisões 17 a 25 têm as partes: o que a função responde, quanto esperar, como uma conexão falha. O loop que junta tudo ainda tinha casos em aberto. O SIGTERM pode chegar em qualquer ponto, também com records esperando na memória. Um erro pode vir da própria espera. E a decisão 18 dizia que o fim do cliente não é um evento, então um programa que só escreve os eventos nunca diria por que parou.

Também havia um problema da linguagem. Em Rattle, um contrato sobre chamadas de sistema passa para quem chama a função. Com a primeira versão do loop, nenhuma função que grava em um arquivo ou em um banco de dados podia ser usada.

## Opções

- **O fim:** só o que a chamada devolve; ou também um evento.
- **Records já recebidos, quando chega o SIGTERM:** jogar fora, já que o offset não andou; ou entregar uma vez.
- **Um erro do relógio ou do `poll` durante uma espera:** seguir sem esperar; ou parar.
- **Os contratos:** só o das chamadas de sistema; só um sem elas, com uma promessa mais fraca sobre de onde vêm os records; ou dois contratos para cada função que chama o Linux.

## Decisão

**Uma conexão, um evento.** Cada conexão que se fecha tem exatamente um evento depois dela: uma nova tentativa ou o fim. O fim também é um evento, com o mesmo motivo que a chamada devolve. Isso corrige a [decisão 18](0018-the-client-reports-what-happens.pt-BR.md). O único fim sem evento é uma configuração recusada: nada começou, nenhuma conexão é feita, e o programa tem um erro a corrigir.

**O offset.** O cliente pergunta ao ListOffsets pelo começo do log uma vez, se nada está salvo. Depois disso, uma conexão nova pede a partir de onde a última estava: o offset depois dos últimos records que a função aceitou. O offset salvo só muda com uma resposta da função.

**As esperas** são as da [decisão 21](0021-how-long-to-wait-and-when-to-stop.pt-BR.md). Elas só voltam a 100 ms depois de um Fetch bom, mesmo sem records. Uma conexão, um ApiVersions, um Metadata ou um ListOffsets que funciona não conta, e uma cota também não.

**Os 60 segundos** de algo que não existe vão da primeira resposta assim até a última, sem nenhuma de outro tipo entre elas. Uma conexão perdida ou um Fetch bom recomeça a contagem.

**Uma cota** fecha a conexão e espera como depois de qualquer erro que passa: a maior entre a espera usual e o tempo que o Kafka pediu, até 30 segundos. O evento dela tem esse tempo, o número da tentativa e a espera.

**SIGTERM:**

| Quando chega | O que o cliente faz | O que fica salvo |
|---|---|---|
| Em uma conexão, um pedido ou uma espera antes de tentar de novo | sai na hora | como antes |
| Com uma resposta inteira já recebida | entrega uma vez, e sai depois da resposta da função | o que a função diz |
| Enquanto a função trabalha | espera a resposta dela, e sai sem outra chamada | o que a função diz |
| Na espera de um `TryAgain`, com records ainda na memória | sai na hora, sem chamar a função de novo | `saved_to` |

**Uma espera interrompida**, `EINTR`, continua com o tempo que falta. **Qualquer outro erro do relógio ou do `poll` em uma espera para o cliente.** Sem esperar, ele tentaria de novo milhares de vezes por segundo.

**Um `TryAgain` com tudo salvo** espera 1 segundo como os outros, e o cliente segue para o próximo Fetch.

**Dois contratos.** Cada função que chama o Linux tem um contrato com a lista das chamadas de sistema, para quem quer saber exatamente o que foi feito, e um sem ela, para o loop. Os dois são provados, cada um com a sua prova. O loop e o que o chama não têm a lista das chamadas, então são marcados com `#[unconfined]`. Isso muda a [decisão 1](0001-raw-system-calls-and-pure-codecs.pt-BR.md), que queria isso só na camada fina.

O que o segundo prova é menos. Os records que a função recebe são exatamente o que uma resposta bem formada, a um pedido a partir daquele offset, daria. Ele não prova que o Kafka mandou essa resposta, nem que uma hora foi a que o relógio deu: sem a lista de chamadas, uma prova pode usar uma resposta que nunca existiu. Essa parte fica com os testes e com a leitura do código. Os contratos com a lista continuam dizendo isso, cada um da sua função.

## Consequências

- A função pode gravar em um arquivo ou em um banco de dados.
- Para o próprio loop, a prova não diz quais chamadas de sistema foram feitas, nem que as respostas são as que o Kafka mandou. Uma mudança no loop precisa dos testes e de uma leitura com cuidado, também quando a prova passa. Os testes olham isso de fora: os records que chegam, e um `close` e um evento para cada conexão.
- A prova de cada uma dessas funções é mais longa, porque diz algumas coisas duas vezes.
- O que a função diz que salvou é aceito como verdade. Que os dados estão mesmo lá depende de quem escreve a função, e a dos testes daqui salva os records e o offset no mesmo arquivo, de uma vez.
- Depois de um SIGTERM com uma resposta em mãos, o tempo para sair depende da função.
