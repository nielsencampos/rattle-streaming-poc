# 13. Dois feeds: o do dia e o da semana

[English](0013-two-feeds-the-day-and-the-week.md) · **Português (Brasil)** · [Español (Latinoamérica)](0013-two-feeds-the-day-and-the-week.es-419.md)

**Aceita**, em 23/12/2026 · [Todas as decisões](README.pt-BR.md)

## Contexto

A USGS publica um terremoto em minutos e o altera por dias. Nos 30 dias antes de 23/12/2026, a última alteração veio mais de 1 hora depois do evento em 76,7% deles, mais de 24 horas em 53,0% e mais de 7 dias em 20,0%.

## Opções

- **Só a última hora ou o último dia.** Pequeno e rápido. Perderíamos a maioria das alterações que vêm depois.
- **O último mês, a cada minuto.** Perde menos e baixa os mesmos 10.000 eventos o tempo todo.
- **A API de busca,** que consegue pedir só o que mudou. Mais um formato de perguntas, com limites próprios.
- **O último dia a cada minuto e a última semana a cada hora.**

## Decisão

`all_day` a cada 60 segundos e `all_week` a cada hora. O primeiro traz o que é novo, e o segundo, as alterações dos últimos dias.

Uma requisição diz qual versão já temos, e a USGS responde 304 se nada mudou. Nunca pedimos antes do que o cache da resposta permite. Cada requisição tem 30 segundos para cada etapa da conexão. Depois de um erro, a espera começa em 60 segundos e dobra, até 15 minutos.

## Consequências

- Uma alteração que vem mais de 7 dias depois do evento se perde. Na versão final, isso é aceito.
- A semana vai primeiro quando o programa começa, já que tem as versões mais antigas.
- Se o programa parar por menos de uma semana, nenhum evento se perde, mas as versões intermediárias podem se perder.
- Um evento com problema é registrado no log, contado e deixado de fora, e os outros seguem. Um feed que não pode ser lido é um erro e é pedido de novo.
