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

## Pull request 2: a migration

25/12/2026, no mesmo tipo de contêiner na nuvem. A migration 0004 acrescenta os horários de chegada, o último registro de cada partição e o índice dos IDs trocados. As permissões não mudaram: elas valem para tabelas inteiras.

**O horário e a chave do último registro não são o que parecem.** A primeira ideia é um `timestamptz` e um `text`. Mas o consumer também passa pelos registros que recusa, e a [decisão 39](../adr/0039-what-is-refused-and-what-stops.pt-BR.md) recusa, entre outros, um horário fora do limite e uma chave que não é o ID. Essas colunas não aceitariam alguns deles, e o consumer pararia em um registro que devia recusar. Por isso, o horário é um `bigint` em milissegundos e a chave é um `bytea`. Um teste grava o maior e o menor número de 64 bits, e uma chave que não é UTF-8. O mantenedor escolheu os nomes.

**A regra dos IDs** agora é um teste: 150 histórias aleatórias, com sementes fixas, comparadas com o modelo depois de cada mensagem, e não só no fim. A regra foi quebrada de propósito de cinco maneiras, uma de cada vez:

| O que foi mudado | Histórias que falharam |
|---|---|
| A versão mais antiga vence | 143 |
| Os ponteiros não são seguidos | 126 |
| As linhas que apontam para um ID ficam de fora | 58 |
| Nenhuma regra para o empate | 34 |
| Os IDs seguem a ordem de um idioma, `en-x-icu`, e não byte a byte | 45 |

**O que o teste não consegue ver aqui:** tirar o `COLLATE "C"` não mudou nada. A imagem do PostgreSQL é Alpine, cuja ordem é byte a byte mesmo com `en_US.utf8`. A regra mantém o `COLLATE "C"`, já que outra imagem pode ter outra ordem.

**O modelo de dados** foi relido contra os ADRs 39 a 44. Ele ainda dizia que um ID antigo pode apontar para uma linha que ainda não existe, e a decisão 43 não permite mais isso.

## Os consumers em Python e em Go vêm antes

25/12/2026. O mantenedor sugeriu fazê-los nesta fase, ao lado do de Rattle, como mais uma verificação. O [plano](../plan.pt-BR.md#três-consumers-que-se-conferem) diz como.

**O que isso mostrou antes de qualquer código:** a [decisão 39](../adr/0039-what-is-refused-and-what-stops.pt-BR.md) diz que o motivo de uma recusa é um de uma lista fixa, e nenhum texto tinha essa lista, nem qual motivo vale quando uma mensagem tem dois defeitos. Com um consumer só, ninguém notaria.

O plano também ganhou as colunas e o índice da migration 0004.

## Pull request 3: as linhas de log

25/12/2026, no mini PC, com o compilador. `rattle/log` monta uma linha e a entrega ao Linux, ou a perde. A [decisão 45](../adr/0045-one-line-that-may-be-lost.pt-BR.md) tem o formato e os motivos. O mantenedor aprovou a especificação antes de qualquer código, com o corte em 512 bytes no lugar de 1.000, para que a linha mais longa passe de 4.037 para 2.085 bytes, bem abaixo dos 4.096 que o Linux escreve em um pipe de uma vez.

**O que está provado:** seja qual for o texto, a única quebra de linha é o último byte e o resto é ASCII visível; a linha é exatamente a da definição, com no máximo 2.085 bytes; a data existe no calendário e é a daquele milissegundo; e `write` faz só as suas três chamadas, em ordem, e nunca entra em pânico.

**O que só está testado,** por `scripts/check_log.py`, em 14 casos que rodam ao mesmo tempo, em menos de um segundo: um pipe cheio, um que enche, um que ninguém lê, um arquivo, um disco sem espaço, nenhuma saída de erros, as chamadas que o `strace` vê, e a hora contra a do Python.

**O que travou:**

- **A data era uma árvore de 8.029 anos.** A definição tira um ano de cada vez, e o verificador a abria inteira. A definição agora fica fechada, e as provas falam do ano, do mês e do dia encontrados.
- **O primeiro experimento sem saída de erros estava errado.** O `strace` dá uma ao programa que ele inicia. O experimento foi refeito sem ele.
- **O `strace` não vê o relógio,** que o Linux responde sem uma chamada de sistema. Então um relógio que falha está provado, mas não testado.

**Quebras de propósito.** 22 mudanças só no programa: a prova recusou todas. Depois, 9 com o mesmo erro no programa e na definição, o que uma prova muitas vezes não consegue ver:

| O mesmo erro nos dois | Quem recusou |
|---|---|
| Anos bissextos só pelo 4 | A prova |
| O byte DEL vai como é | A prova |
| Uma quebra de linha vai como é | A prova |
| Hexadecimal com letras maiúsculas | Os exemplos e `check_log.py` |
| A barra invertida vai como é | Os exemplos e `check_log.py` |
| `WARN` no lugar de `WARNING` | Os exemplos e `check_log.py` |
| Espera 1 segundo por espaço | Só `check_log.py` |
| Outro relógio | Só `check_log.py` |
| A saída padrão | Só `check_log.py` |

As três últimas precisam de `check_log.py`, que não roda no CI, porque o CI não tem o compilador.

**O que a revisão achou:** a [decisão 44](../adr/0044-when-docker-starts-it-again.pt-BR.md) deixa o motivo de uma parada para a última linha do log, e essa linha também pode se perder. A decisão 45 agora diz isso.

**Tempo:** cerca de 20 minutos do primeiro arquivo até a revisão, com umas 18 tentativas da prova. A especificação e os experimentos antes dela não foram cronometrados.
