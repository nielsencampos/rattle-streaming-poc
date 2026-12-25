# Diário da Fase 5: o consumer

[English](phase-5.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-5.es-419.md)

O que foi tentado, o que travou, como se resolveu e quanto tempo levou. Um assistente de IA faz o trabalho. Os experimentos desta página foram programas descartáveis, fora do projeto: o que importa deles está aqui.

## Antes do primeiro pull request: o reconhecimento

25/12/2026. O reconhecimento não foi feito no mini PC do mantenedor, e sim em um contêiner na nuvem com 4 núcleos e 15 GiB. Ele tem o Docker e não tem o compilador do Rattle, então nada aqui foi provado. Programas em Python fizeram perguntas a um PostgreSQL 19.0 real e ao Docker 29.10.2. Cada caso rodou uma vez, exceto onde o texto diz mais.

**O que surpreendeu:**

- **Uma mensagem válida poderia parar o consumer para sempre.** O formato permite um ID de até 32.767 bytes, e o PostgreSQL recusa um de 2.800 no índice. Ele também recusa horários extremos. É a [decisão 39](../adr/0039-what-is-refused-and-what-stops.pt-BR.md).
- **Um lote grande poderia nunca ser salvo.** 10.000 eventos em uma transação levaram 10,02 s, acima de qualquer limite que o `docker stop` permite. É a [decisão 40](../adr/0040-a-large-response-is-saved-in-parts.pt-BR.md).
- **Faltava um índice.** Sem ele, cada 1.000 eventos demoravam mais que os 1.000 anteriores. Isso e um ID que volta sozinho são a [decisão 43](../adr/0043-an-old-id-points-to-the-current-one.pt-BR.md).

**A regra dos IDs** foi comparada com um modelo de umas 10 linhas, em 150 histórias aleatórias. Nenhuma foi diferente.

**O que deu errado:** o assistente disse ao mantenedor, de memória, que o `on-failure` não inicia um programa de novo depois que o próprio Docker reinicia. O teste mostrou que inicia. Está na [decisão 44](../adr/0044-when-docker-starts-it-again.pt-BR.md).

**A questão da `libpq`.** A Fase 4 viu que ela entra em um servidor que não assina. Antes de isso ir para o relatório, o mantenedor pediu para verificar se é preciso avisar o PostgreSQL. Não é: o código da `libpq` já descreve isso, e há uma opção que recusa um servidor assim. A [decisão 36](../adr/0036-only-a-server-that-signs.pt-BR.md) agora diz isso.

| O servidor falso | A `libpq` 18.7, por padrão | Com `require_auth=scram-sha-256` |
|---|---|---|
| Pede SCRAM, e deixa a assinatura de fora | Entra | Recusa |
| Envia uma assinatura errada | Recusa | Recusa |
| Não pede nada | Entra | Recusa |

**Não foi tentado:** um computador que reinicia de verdade, a velocidade do programa em Rattle, e com que frequência a USGS envia um ID sem os outros.

**O que a revisão achou.** O primeiro texto da [decisão 42](../adr/0042-after-not-known-read-the-offset.pt-BR.md) pararia o serviço de vez depois de um reinício em um mau momento, sem mais ninguém mudando o offset. Foi corrigido antes do pull request.

O mantenedor aprovou as decisões: são os ADRs 39 a 44.
