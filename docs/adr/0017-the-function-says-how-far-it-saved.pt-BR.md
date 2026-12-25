# 17. A função diz até onde salvou

[English](0017-the-function-says-how-far-it-saved.md) · **Português (Brasil)** · [Español (Latinoamérica)](0017-the-function-says-how-far-it-saved.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

Quem usa o cliente entrega uma função que salva os records, e nunca escreve o loop. O cliente só pode avançar depois de um sim. Mas sim ou não é pouco: a função pode salvar os primeiros records de um batch e então achar um que tem de parar tudo, como uma mensagem de versão desconhecida. Se ela só pudesse dizer "pare", os records antes desse estariam salvos, mas não contados.

## Opções

- **Uma closure que responde sim ou não.** É simples, mas não diz até onde chegou. O Rattle também não deixa passar uma função que só tem contrato de IO.
- **Um trait cujo método responde até onde salvou.** O trait pode ter um valor que só existe na prova: a posição antes da qual tudo está salvo.
- **Conferir a resposta ao rodar**, ou **pôr os limites dela no contrato**, para que a prova recuse uma errada.

## Decisão

Quem usa implementa um trait. O método dele recebe os records de uma resposta, o offset onde eles começam e o próximo offset depois deles, e responde uma de três coisas:

- `Saved`: todos, até o próximo offset.
- `TryAgain { saved_to }`: tudo antes de `saved_to` está salvo. O cliente guarda os records na memória, espera 1 segundo, depois o dobro a cada vez, até 30, e entrega o que falta. A espera volta ao começo quando a função avança.
- `Stop { saved_to, reason }`: tudo antes de `saved_to` está salvo, e o cliente para com esse motivo, cujo tipo é de quem usa.

`saved_to` é o próximo offset a ler. Para uma mensagem que não dá para ler, é o offset dela, então a próxima execução para no mesmo lugar.

A prova tem três partes:

- **O que o cliente prova a cada chamada:** todo record está do começo em diante e antes do próximo offset, e nada do que está salvo vem depois do começo.
- **O que o loop dele prova a cada volta:** entre o que está salvo e o começo, não há nenhum record para a aplicação. Sem isso, um protótipo que pulava os records deixados por um `TryAgain` passou na prova ([diário](../journal/phase-3.pt-BR.md)). O que ele não prova, que as respostas são as que o Kafka mandou, está na [decisão 26](0026-the-loop-tries-again-tells-and-ends.pt-BR.md).
- **O que a função tem de provar:** `saved_to` não vem antes do começo nem depois do próximo offset, e a posição dela é exatamente `saved_to`.

A prova recusa um `saved_to` fora desses limites, então nada o confere ao rodar.

**Uma resposta só com batches de controle** não tem nada para entregar. O offset avança na memória e é salvo com os próximos records. Ao reiniciar, esses batches são lidos de novo, sem dano.

**SIGTERM.** O programa cria o `Signals`, antes de tudo, e o empresta ao cliente: uma biblioteca não deve mudar os sinais do processo, e o consumer da Fase 5 também vai abrir o PostgreSQL. Um sinal durante a função espera a resposta dela, e então o cliente sai, seja qual for a resposta. Um sinal durante qualquer espera, inclusive a de um `TryAgain`, acaba com ela na hora, sem nova tentativa. O cliente devolve o offset até onde tudo está salvo.

## Consequências

- A garantia chega a quem usa pelo que o cliente prova a cada chamada. Desde a [decisão 26](0026-the-loop-tries-again-tells-and-ends.pt-BR.md), o loop também tem um fim, e o contrato dele diz o que está salvo ali. Que ele termina não está provado.
- Que os records estão mesmo no banco é a palavra da função. O cliente não tem como ver.
- Um programa compilado sem as provas não tem garantia nenhuma, nem sobre `saved_to`.
- Que nenhum record falta também depende de o Kafka mandar todos os que tem. Isso é uma suposição.
- A função faz o seu próprio IO, então nenhum contrato lista todas as chamadas de sistema do loop.
- Uma função que nunca responde segura o SIGTERM. O limite de tempo do PostgreSQL é trabalho da Fase 5.
- No nosso consumer, só uma mensagem de versão desconhecida para o cliente. A [decisão 39](0039-what-is-refused-and-what-stops.pt-BR.md) diz o que acontece com as outras que não podem ser lidas.
