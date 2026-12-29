# 59. Os 8 segundos são da tentativa inteira

[English](0059-the-eight-seconds-are-of-the-whole-try.md) · **Português (Brasil)** · [Español (Latinoamérica)](0059-the-eight-seconds-are-of-the-whole-try.es-419.md)

**Aceita**, em 26/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Um sinal não interrompe uma transação ([35](0035-a-signal-does-not-stop-a-save.pt-BR.md)), por isso a decisão [40](0040-a-large-response-is-saved-in-parts.pt-BR.md) deu 8 segundos a cada `save`, abaixo dos 10 do `docker stop`. Mas, depois de uma resposta que não se sabe, o programa abre uma conexão e lê o offset antes de salvar de novo ([42](0042-after-not-known-read-the-offset.pt-BR.md)). Com 8 segundos para cada passo, um sinal que chega logo depois da leitura poderia esperar muito mais que 10.

A leitura também precisava de regras: quando fazer, quem decide com o que ela encontrou, e o que fazer com uma linha que não faz sentido.

## Opções

- **Um limite para cada passo.** Cada um é fácil de escolher, mas o que o `docker stop` vê é a soma deles.
- **Um prazo para a tentativa inteira,** e cada passo recebe o que resta dele.

## Decisão

**Um prazo só.** Uma tentativa tem 8 segundos, do primeiro passo da conexão nova até a resposta ao `COMMIT`. O relógio é lido no começo, e de novo antes de cada passo depois da conexão. Se não resta nada, ou se o relógio não responde, esse passo recebe 0 e a tentativa termina.

**Sem conexão, o offset vem primeiro.** Uma conexão só continua depois de uma parte salva, ou depois de um offset no meio da parte. Depois de qualquer outro fim ela é fechada, e a próxima tentativa abre outra, lê o offset, e entrega a `settle` esse offset e nenhum outro. A transação só começa se `settle` disser que sim.

**O programa guarda mais uma coisa entre duas tentativas:** se a última terminou em uma recusa que já estava lá ([47](0047-a-row-that-is-already-there.pt-BR.md)). Com o offset ainda no mesmo lugar, isso é outro log.

**Um sinal** interrompe a conexão e a leitura na hora. Nunca interrompe uma transação.

**Uma linha que não faz sentido faz o consumer parar:** dois offsets que não são seguidos, ou um número que não tem 8 bytes. Só o consumer escreve ali, então adivinhar poderia perder registros.

**Uma mensagem do PostgreSQL** pode ter tantos bytes quanto uma resposta do Kafka: 104.858.624. A linha do offset tem a chave de um registro, que pode ser grande.

## Consequências

- Provado, sobre as chamadas de sistema: uma parte só é dada como salva depois de uma de duas respostas do PostgreSQL, ao `COMMIT` com os comandos dessa parte, ou à pergunta do offset, com o que vem depois do último registro dela.
- Provado: cada passo depois da conexão recebe 0, ou no máximo o que resta dos 8 segundos desde a primeira leitura do relógio.
- Provado: uma conexão nunca se perde, e uma tentativa que tem conexão não abre outra.
- Não provado, mas testado com um PostgreSQL real: qual coluna é cada valor da linha, que a linha é a deste tópico e desta partição, e que os comandos que a conexão prepara são os das partes. O contrato diz que ela prepara alguma lista, e não qual, porque uma especificação em Rattle não consegue citar uma constante feita de estruturas.
- No pior caso, o programa sai cerca de 9 segundos depois de um sinal: os 8 de uma transação que acabou de começar, e 1 da despedida.
- Com a leitura, uma transação tem menos de 8 segundos. Se a conexão está tão lenta assim, a tentativa seguinte também estará, e nada anda até o PostgreSQL melhorar.
