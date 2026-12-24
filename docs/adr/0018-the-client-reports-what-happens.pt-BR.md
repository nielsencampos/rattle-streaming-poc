# 18. O cliente avisa o que acontece, e não escreve log

[English](0018-the-client-reports-what-happens.md) · **Português (Brasil)** · [Español (Latinoamérica)](0018-the-client-reports-what-happens.es-419.md)

**Aceita**, em 24/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

As bibliotecas não escrevem log: é a decisão 12 do [plano](../plan-1.0.pt-BR.md). Mas um cliente que perde a conexão e tenta de novo por uma hora, calado, parece igual a um que não tem nada para fazer.

## Opções

- **Devolver um evento e deixar que quem usa chame de novo.** Aí quem usa escreve o loop.
- **Uma fila de eventos** que quem usa lê. Ela precisa de uma thread ou de um limite.
- **Um segundo método do trait**, que o cliente chama a cada evento.

## Decisão

O trait da [decisão 17](0017-the-function-says-how-far-it-saved.pt-BR.md) tem um segundo método, que recebe cada evento como um valor com tipo: conectou, perdeu a conexão e por quê, um código de erro do broker e em qual pedido, uma cota e o seu `throttle_time_ms`, a função pediu para tentar de novo, e está parando. Cada nova tentativa tem o seu evento, com o número dela e quanto o cliente vai esperar antes, então nenhuma espera fica calada.

O método não devolve nada, e o contrato dele diz que ele não muda o que está salvo. O fim do cliente é o que a chamada devolve, com o motivo e o offset. Ele também é um evento, desde a [decisão 26](0026-the-loop-tries-again-tells-and-ends.pt-BR.md), que corrige esta.

## Consequências

- Um log que falha não para o cliente nem perde um record.
- Um método que nunca termina ainda para tudo, e nenhuma prova impede isso.
- O consumer da Fase 5 decide o que vira linha de log. Nenhum evento leva o conteúdo de um record.
