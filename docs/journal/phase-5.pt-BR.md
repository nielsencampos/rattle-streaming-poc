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

Em 26/12/2026, o mantenedor pediu mais um passo no fim desta fase: um [ensaio da Fase 7](../plan.pt-BR.md#um-ensaio-da-fase-7), com uma execução de cada consumer, para que nada grande precise mudar lá. Só de escrever isso, uma coisa já apareceu: o plano da Fase 7 tinha um usuário do PostgreSQL para cada consumer, e os textos desta fase dão o mesmo para todos. O mantenedor escolheu um usuário só. Os logs das execuções também ficam guardados no repositório, aqui e na Fase 7.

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

## O consumer em Python: os motivos, e o tópico dos testes

25/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB, com Docker e sem o compilador do Rattle. O assistente leu só os textos, e nada do código do consumer em Rattle. Antes de qualquer código do consumer, programas descartáveis perguntaram a um Kafka 4.4.0 e a um PostgreSQL 19.0 reais.

**O que três sessões acharam lendo os mesmos textos,** antes de qualquer código de um consumer. A ideia de adiantar Go e Python foi do mantenedor.

- **Uma versão desconhecida com outro defeito: para ou recusa?** A sessão do consumer em Go fez essa pergunta e mais cinco que a lista de motivos tinha de responder. Esta era a mais séria: dois programas poderiam parar em offsets diferentes, os dois seguindo os textos. Esta sessão chegou às mesmas lacunas, e a [decisão 46](../adr/0046-the-first-defect-gives-the-reason.pt-BR.md) as fecha. O `testdata/records-v1.json` tem 92 records e as tabelas que eles têm de deixar.
- **Um reinício em um mau momento poderia parar o serviço.** Esta sessão viu que a segunda tentativa de uma parte com um record recusado dá `23505`, e um PostgreSQL real mostrou isso. Um consumer em Rattle que seguisse os textos também pararia. O erro estava nas decisões 41 e 42, que o assistente escreveu e revisou antes do pull request, e a revisão não o viu.
- **O mesmo na primeira linha de `consumer_offsets`.** A sessão de planejamento suspeitou disso ao ler a proposta desta, e o PostgreSQL também mostrou. Os dois casos são a [decisão 47](../adr/0047-a-row-that-is-already-there.pt-BR.md).
- **O nome do tópico não podia mudar.** A decisão 41 manda dar outro nome ao tópico, e o producer o tem fixo no código. Ele vira uma configuração no pull request do programa.

**O limite disto:** veio da leitura dos textos e de testes com servidores reais, e não de comparar programas, que ainda não existem. O mesmo assistente trabalha nas três sessões.

**Como o arquivo foi conferido.** Um programa descartável fez as tabelas com um modelo simples. Outro salvou os records bons em um PostgreSQL real, com a regra dos IDs dos testes das migrations, e `earthquakes` e `earthquake_revisions` saíram iguais. Os records foram para um Kafka real e voltaram iguais, com as chaves e os valores nulos, os vazios, e os sem horário. O Kafka recusa um horário depois do ano 9999, exceto se o tópico permitir, e aceita um antes do ano 1.

**O que ficou sem explicação:** na primeira vez que a `librdkafka` leu esses records, nada chegou por 10 segundos, e o programa desistiu. Em mais de 130 leituras depois dessa, com uns 30 brokers novos, isso não se repetiu. A causa não é conhecida.

**A primeira versão do arquivo deixava passar uma ordem errada.** Um validador descartável seguiu a lista, e depois a lista foi mudada de propósito, com um motivo passado para antes de outro. Só com pares de vizinhos, 24 ordens erradas davam os mesmos motivos. Agora cada motivo também aparece com tudo o que vem depois errado, e só não são vistos os cinco pares que nunca podem vir juntos, como sem profundidade e profundidade fora do limite.

**Ainda não testado:** um consumer real, já que não existe nenhum.

**Tempo:** cerca de 7 minutos para ler, experimentar e propor, e 15 para esta parte, sem a espera pelas respostas do mantenedor.

### As verificações de um record

25/12/2026. Uma função sem IO, em `tremor_consumer/validate.py`, dá o evento ou o primeiro motivo da lista. Ela usa o decoder do producer, que já recusava tudo o que a página diz. Os 92 records e as outras 4 paradas deram o que o arquivo espera, na primeira execução.

**O arquivo consegue ver um erro?** Cada limite foi movido em um, para cada lado, um de cada vez: 22 mudanças, e os exemplos falharam em todas. Depois, 300.000 mensagens, feitas ao mudar bytes dos exemplos ao acaso, deram um motivo, um evento ou uma parada, e nunca outro erro.

**Tempo:** cerca de 3 minutos para o código e os testes dele.

### A gravação no PostgreSQL

25/12/2026. O `tremor_consumer/store.py` salva os records em partes, pelas regras das decisões 5, 41, 42, 43 e 47. A [decisão 48](../adr/0048-how-python-sees-time-and-errors.pt-BR.md) diz onde o Python difere do Rattle. As tabelas dos exemplos saíram como esperado, em partes de 1, 7 e 1.000 records.

**O `COMMIT` que ninguém ouviu** foi feito de verdade: o PostgreSQL esperou por um segundo servidor que não existe, o tempo acabou, e a tentativa seguinte chegou com a primeira transação ainda aberta. Com e sem records recusados, na primeira parte e em uma posterior, nada foi salvo duas vezes, e não houve `23505`.

**Os exemplos compartilhados tinham dois buracos.** O código foi quebrado de propósito, um lugar de cada vez, 17 vezes. Sem a regra de que uma versão mais antiga não substitui uma mais nova, nenhuma tabela mudou: um record posterior escondia o erro. O mesmo aconteceu com um consumer que esquece os IDs que apontavam para um ID substituído. O `testdata/records-v1.json` agora tem mais 4 records, 96 no total, e os offsets depois do 20 mudaram. Um consumer em Go ou Rattle com esses erros também teria passado.

**Um buraco estava nos testes desta parte:** uma recusa que já existia precisava ser esquecida depois da leitura do offset, e nada falhava sem isso. Agora um teste falha. Uma das 17 quebras, uma conexão que nunca é fechada, não deu falha: os testes ficaram parados, à espera das tabelas que ela segurava.

**Um teste que falhou 2 vezes em 12.** O PostgreSQL começa a esperar pelo segundo servidor algum tempo depois de ler a configuração, então algum `COMMIT` não esperava. O teste agora aguarda até que um espere. Depois disso, passou 12 vezes em 12.

**O que quase foi para o log:** o erro do PostgreSQL para uma linha recusada tem a linha inteira no detalhe. Agora só sai a mensagem principal.

**Ainda não testado:** o PostgreSQL parado ou morto no meio de uma parte, e o Kafka. Os dois vêm com o programa.

**Tempo:** cerca de 20 minutos, com as quebras e os textos.

### O programa

25 e 26/12/2026. O `consume` lê o Kafka e salva no PostgreSQL. A [decisão 49](../adr/0049-how-python-reads-kafka.pt-BR.md) diz como ele usa a `librdkafka`, e [a página do consumer](../consumer.pt-BR.md) tem a configuração e as frases do log, para os três consumers. O mantenedor pediu essa lista, o teste de uma transação cancelada e uma linha própria para as linhas perdidas.

**Com o feed real:** o producer enviou os 1.854 eventos de uma semana, e o consumer salvou todos em duas partes, de 510 e 540 ms. Nenhum foi recusado.

**Testado com um Kafka e um PostgreSQL reais:** os exemplos compartilhados de ponta a ponta, uma transação cancelada, um consumer morto várias vezes em 8.000 records, cada servidor parado e morto no meio do trabalho, um sinal em três momentos, outro log com o mesmo nome e um tópico que não existe ou que chega tarde. Com `read_committed` no lugar da nossa configuração, o teste da transação cancelada falha, como deve.

**O que só apareceu ao olhar o log real.** Os testes passavam, e uma queda curta do Kafka tinha enchido o log com mais de 100 linhas iguais. E uma pergunta ao Kafka esperava atrás de uma leitura que ele segurava, então um Kafka saudável parecia lento. Agora cada tipo de erro sai uma vez em uma queda, e a pergunta tem uma conexão própria.

**Uma leitura que nunca voltou.** Depois de uma queda do Kafka, a `librdkafka` não leu de novo, com ele já de volta e um record à espera. Parece ser o defeito que a [decisão 11](../adr/0011-confluent-kafka-for-the-producer.pt-BR.md) encontrou no producer. O consumer já tinha a verificação que encontra isso. Ele trocou o cliente 28 segundos depois do começo da queda e continuou.

**A primeira execução do CI falhou,** na preparação de 2 dos 34 testes, com o erro `_DESTROY_BROKER` da `librdkafka`. A sessão de planejamento o mediu, e as evidências estão na [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70). O mesmo erro tem dois casos aqui. Nos testes, o cliente que cria os tópicos tentava `localhost`, que pode ter dois endereços: agora ele usa só IPv4, como os programas. No programa, um Kafka que é morto podia dar o mesmo erro à pergunta de onde o log termina, e o consumer parava de vez. Agora ele continua ([decisão 49](../adr/0049-how-python-reads-kafka.pt-BR.md)). Um teste dá esse erro a ele, e falha sem a mudança. No código da biblioteca, nenhum outro erro próprio dela que chega ao consumer em uma queda faltava na lista.

**Um limite curto demais** nunca deixava a leitura terminar: com menos que os 5 segundos em que o Kafka pode segurá-la, a verificação a recomeçava sem fim. Um teste mostrou isso. O limite agora é de 30 segundos.

**Nenhum `traceback`.** O mantenedor viu que um erro guarda o que o causou, com a linha inteira do PostgreSQL. Só a mensagem do erro vai para o log, e um erro que ninguém esperava dá só o tipo e o lugar dele.

**Não testado:** uma cota, um CRC errado, o Docker iniciando o programa de novo e uma queda de energia. Ainda não há uma imagem deste programa.

**Tempo:** cerca de 35 minutos, com os testes e os textos.

## O consumer em Go: as verificações e as linhas de log

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB, com Docker e sem o compilador de Rattle. O assistente leu os textos, e nada do código dos consumers em Rattle e em Python. Esta própria página contou a ele que o de Python usa o decoder do producer, então ele também não leu esse código. A regra dos IDs, escrita em SQL, que está nos testes das migrations, também ficou sem ler.

**O que existe:** `go/internal/event`, uma função sem IO que dá o evento, um motivo ou uma parada, com um decoder próprio; e `go/internal/logline`, o formatador que dá a `log/slog` o formato da [decisão 45](../adr/0045-one-line-that-may-be-lost.pt-BR.md). O programa ainda não existe. Um comando só, `scripts/check_go.sh`, confere tudo, aqui e no CI.

**A primeira execução** deu o que os arquivos compartilhados esperam, em todos os records, mensagens e linhas. O que falhou estava nos testes: um contava com a linha mais longa de 2.085 bytes, e com o nível `INFO` ela tem 2.082. Algumas linhas também passavam de 100 caracteres, e o novo teste das regras as encontrou.

**O que o Go faz sozinho,** e o formato precisa saber:

- **Um pipe que ninguém lê encerra o programa,** se ele escreve com `os.Stderr`: o Go lhe dá um SIGPIPE. O formatador chama `write` diretamente, e só recebe um erro. Um teste inicia um programa com um pipe assim, e ele segue em frente.
- **Sem saída de erros,** o Go abre `/dev/null` no lugar dela antes de o programa começar. Assim nada mais recebe o número 2, mas as linhas contam como escritas.

**Quebrado de propósito:** 60 mudanças, uma de cada vez, como um limite movido em um, um texto que não é olhado, ou `WARN` no lugar de `WARNING`. Os testes viram todas. Depois, cada motivo foi movido para antes de outro, de 105 maneiras: só 4 não foram vistas, e são pares que nunca podem vir juntos. E cerca de 1.900.000 mensagens mudadas ao acaso não deram nenhum pânico, e cada uma que foi aceita voltou igual ao ser escrita de novo.

**A revisão encontrou** que uma mudança nos arquivos compartilhados podia passar sem ser vista. O Go guarda o resultado de um teste, e o repete se nada mudou em `go/`. Os arquivos ficam em `testdata/`, fora dali. Quando o pull request do consumer em Python mudou `records-v1.json`, os testes em Go disseram "ok" sem ler o arquivo. O comando agora sempre os executa, e os novos records também passaram.

**Uma pergunta para os textos:** a decisão 45 manda dizer quantas linhas se perderam na próxima linha que sair, e também corta o texto em 512 bytes. Se a contagem vier no fim de um texto longo, o corte a leva embora. Isso fica para decidir com os textos das linhas, antes do programa.

**Ainda não testado:** Kafka e PostgreSQL. Isso fica para as próximas partes.

**Tempo:** cerca de 10 minutos para o código, os testes e estes textos. Antes disso, cerca de 5 minutos para ler e propor. A espera pelo mantenedor não conta.

## A biblioteca do Kafka no Python, e o que olhar primeiro

26/12/2026, na sessão de planejamento, em um contêiner na nuvem, com Docker. O mantenedor parou o dia aqui: alguma coisa não cheirava bem, e nada mais entra na `main` antes de isto ser medido.

**O sintoma:** no CI do [pull request 69](https://github.com/nielsencampos/rattle-streaming-poc/pull/69), o programa em Python, 2 dos 34 testes falharam antes de começar. A `librdkafka`, a biblioteca em C que fica por baixo do `confluent-kafka`, deu o erro `_DESTROY_BROKER` enquanto o teste criava o seu tópico.

**Não é só nos testes.** A sessão de planejamento parou ou matou o Kafka 6 vezes, com a configuração do consumer, e o mesmo erro veio duas vezes. O consumer o trata como definitivo: ele para, com código 0, e o Docker não o inicia de novo. Nenhum dado se perde, mas nada é lido até alguém o iniciar. A revisão da sessão de planejamento tinha aprovado esse pull request sem ver isso.

**Um defeito conhecido combina com o CI.** Desde a 2.16.0, a versão usada aqui, um broker cujo nome tem dois endereços conta como fora do ar quando o primeiro falha, e a biblioteca descarta a conexão ([issue 5665](https://github.com/confluentinc/librdkafka/issues/5665)). `localhost` muitas vezes é `127.0.0.1` e também `::1`, e o Docker só abre a porta no primeiro. A correção está nas notas da 2.17.0, que ainda não tem versão final no PyPI.

**Ele não explica o consumer,** que só usa IPv4. Ali, o código da biblioteca mostra que ela também descarta a conexão quando o Kafka cai, e o pedido em andamento recebe esse erro. Nos pedidos de administração, a própria biblioteca o chama de conexão perdida, a tentar de novo.

**A pista já estava no diário,** e o mantenedor se lembrou dela. Na [Fase 1](phase-1.pt-BR.md), o CI tinha tentado o endereço IPv6 de `localhost`, e o producer e o `show-messages` passaram a usar só IPv4. As ferramentas dos testes, escritas depois, não. Na [Fase 3](phase-3.pt-BR.md), o producer de um teste parou de enviar depois de uma queda, porque a `librdkafka` tinha removido o único broker que conhecia. O cliente em Rattle, testado nas mesmas quedas, gravou exatamente o que estava no log. Ele não foi feito para evitar esse defeito: só chama `127.0.0.1`, por IPv4, então não tem um segundo endereço para tentar.

**Ainda não se sabe:**

- Se o defeito conhecido é o que aconteceu no CI. Ele combina, e ninguém provou.
- A causa de uma leitura que, uma vez, não voltou depois de uma queda, e se a [decisão 11](../adr/0011-confluent-kafka-for-the-producer.pt-BR.md) tem a mesma causa.
- Se importa que o Kafka se anuncie como `localhost` enquanto o consumer chama `127.0.0.1`. O cliente em Rattle ignora o endereço anunciado ([decisão 22](../adr/0022-where-the-client-connects-and-starts.pt-BR.md)).

**O plano,** nesta ordem:

1. Medir, um caso de cada vez: `localhost` com IPv4 e IPv6, e só com IPv4; o Kafka anunciado como `localhost` e como `127.0.0.1`; a biblioteca de hoje e a candidata da 2.17.0, só para comparar; e o cliente em Rattle, que não tem a `librdkafka`.
2. Decidir com os números. O palpite de hoje: o consumer espera depois desse erro, e os testes usam só IPv4. O endereço anunciado só muda se isso ajudar, já que as capturas do Rattle o têm dentro.
3. Corrigir o pull request 69, com um teste que falha sem a correção.
4. Depois, o decoder em Rattle, a próxima parte em Go, e o resto. Os três programas são comparados um de cada vez, nunca juntos.

### Isso ia ficar mascarado

O primeiro conselho da sessão de planejamento foi pôr o `_DESTROY_BROKER` na lista dos erros que passam, com um teste. O CI ficaria verde, o pull request entraria na `main`, e ninguém procuraria a causa. O consumer voltaria sozinho, e o defeito conhecido, a ligação com a Fase 3 e a leitura que nunca voltou ficariam fora de vista.

**O mantenedor mudou o rumo, três vezes:** disse que havia algo errado quando o assistente já estava dando boa noite; pediu para olhar o IPv4 e o IPv6, o que levou ao defeito conhecido; e mandou ler o diário, onde a pista estava desde a Fase 1. O assistente tinha este diário à mão quando revisou o pull request, e não ligou os pontos.

**A regra daqui em diante:** um erro que só aparece às vezes se fecha com a causa, ou com "causa não conhecida" escrito no diário. Contornar pode, desde que o texto diga que é um contorno.

### As medições

26/12/2026, no mesmo tipo de contêiner, com 4 núcleos. O mantenedor as pediu antes de corrigir qualquer coisa ou contar a outros: pelo menos 1 erro em 10 rodadas, e a bateria inteira 3 vezes. Todos os números, e o menor script, estão na [issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70), a primeira deste projeto. Ela continua aberta.

**Eram três problemas, e não um:**

| Problema | 2.16.0, usada aqui | 2.17.0-RC2 |
|---|---|---|
| Criar um tópico, quando `localhost` tem dois endereços e só responde em um deles | 28 erros em 1.020 | 0 em 1.020 |
| Perguntar os offsets enquanto o Kafka é morto | em 10 de 30 quedas | em 6 de 30 quedas |
| Um producer que nunca mais se conecta, depois que o Kafka diz que não tem brokers | 28 de 60 | 26 de 60 |

- **O primeiro combina com o CI.** Ele precisa dos dois endereços: com um só, 0 em 1.020. Vem cerca de 3 vezes em 100, então rodar o CI de novo podia dar verde por sorte.
- **O segundo pode parar o consumer.** Veio em 23 de 45 quedas com `docker kill`, e em nenhuma de 45 com `docker stop`. O Kafka anunciado como `127.0.0.1` também o teve, em 7 de 30, então o endereço anunciado fica como está.
- **O terceiro é o da Fase 3,** e a versão candidata não o corrigiu. Um producer novo sempre escreveu, então a [decisão 11](../adr/0011-confluent-kafka-for-the-producer.pt-BR.md) continua necessária.

**No seu próprio ritmo, o consumer não parou:** 8 leitores, em 10 quedas, com cada versão. Ele pergunta os offsets raramente, e o teste acima pergunta sem pausa. O risco é real, e pequeno.

**Uma primeira tentativa enganou.** Com 8 tentativas de cada versão, o producer ficou mudo em 3 com a 2.16.0 e em nenhuma com a candidata, e a sessão de planejamento deu isso ao mantenedor como boa notícia. Com 60 de cada, não houve diferença.

**Ainda não se sabe:** a causa da leitura que, uma vez, não voltou. Todos os 16 consumers receberam o novo record depois de cada uma das 10 quedas, com as duas versões. E ninguém confirmou que o segundo endereço do CI foi o que falhou lá: aqui ele foi simulado com `127.0.0.2`, já que o contêiner não tem IPv6. O cliente em Rattle ainda não foi medido.

### A segunda rodada, e a causa de um deles

26/12/2026, no mesmo dia. Os scripts foram escritos de novo, completos, para qualquer pessoa rodar, e os três problemas vieram outra vez. Os números e os scripts estão em [um comentário da issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70#issuecomment-8094830693).

**A causa do segundo problema é conhecida.** O log da biblioteca a mostra. O Kafka morre, a pergunta falha, e a biblioteca vai perguntar de novo. Antes disso, ela recomeça pelos primeiros endereços e joga fora o broker que estava com a pergunta à espera. A pergunta então falha com `_DESTROY_BROKER`, e ela não tenta de novo depois desse erro.

**O consumer do pull request 69, antes e depois da mudança,** com 8 leitores que perguntam sem pausa, e o Kafka morto 30 vezes com cada código: antes, um leitor parou 6 vezes. Depois, nenhum parou, e o erro veio 5 vezes. Todos os leitores receberam todos os records novos.

**O producer que fica mudo tem duas correções,** ainda abertas na biblioteca, nos números 5714 e 5715 dela. No mesmo teste, nenhum producer ficou mudo com elas, 0 de 90 com cada uma. A candidata da 2.17.0, nas rodadas entre eles, teve 15 de 90. O mantenedor autorizou esse teste, já que ele roda código que os autores da biblioteca ainda não aceitaram. Tudo ficou no contêiner, e não está no projeto.

**Um teste que raramente falha diz pouco.** Com a máquina livre, o novo script do producer mudo teve 1 de 30 com a 2.16.0. Com ela ocupada, teve 15 de 30. Por isso, as correções foram testadas dos dois jeitos.

## A comparação dos consumers

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. O `scripts/compare_consumers.py` roda um consumer de cada vez, cada um com um PostgreSQL vazio, e compara tudo o que eles deixam: todas as colunas de todas as tabelas, menos as horas da gravação, as recusas no log, quantos records ele diz que salvou, a última linha e o código de saída.

**Os três ainda não foram comparados.** Hoje só existe o de Python. Os de Go e de Rattle entram com o comando deles, e nada muda no script.

**Dois tópicos.** Um tem os exemplos do `records-v1.json` antes da versão desconhecida, e depois 1.854 mensagens reais. O outro é o arquivo inteiro dos exemplos, em que o consumer tem que parar no offset 94. As mensagens reais são uma semana do USGS, guardada em `testdata/feed-week.json`: um dia tem só umas 235, menos que uma parte de 1.000 records ([decisão 40](../adr/0040-a-large-response-is-saved-in-parts.pt-BR.md)).

**As mensagens reais também têm um resultado esperado.** A sessão de planejamento pediu isso, já que comparar um consumer com ninguém confere pouco. O script lê cada mensagem com um pequeno decoder próprio, e segue os IDs com o modelo simples que os testes das migrations já tinham. Com os exemplos, esse modelo dá exatamente as tabelas do arquivo.

**A primeira diferença foi um erro do script.** Ele tinha juntado as linhas dos exemplos e as da semana como se não tivessem nada em comum. Mas o primeiro exemplo é um evento real, `av94561928`, e estava no feed daquele dia. A primeira chegada é a que fica, então o certo era o consumer.

**Estragado de propósito.** Os testes mudam um valor, uma hora em um microssegundo e o offset, e tiram e acrescentam uma linha, em um PostgreSQL real. O script diz a tabela, a linha, a coluna e os dois valores, ou qual lado tem a linha. Depois, o consumer em Python foi mudado de três jeitos:

| O que foi mudado | O que o script viu |
|---|---|
| Um record some de cada parte grande, e o offset segue | As linhas que faltam, só com as mensagens reais |
| A longitude passa por um ponto flutuante de 32 bits | 1.248 diferenças |
| Uma versão repetida muda a sua linha | O PostgreSQL não deixa, e o consumer parou antes do fim |

**O primeiro passa só com os exemplos,** já que todos cabem em uma parte pequena.

**A saída.** O comando recebe um SIGTERM, como o do Docker, e tem 10 segundos. O `uv run` repassa o sinal: a última linha do consumer diz isso. Estes casos dão um erro próprio, com o fim do log: um consumer que sai antes do fim, um com o offset parado por 60 segundos, um que não ouve o sinal, e um comando que termina e deixa o seu consumer rodando. Um log que diz que perdeu linhas também é um erro, já que não dá para comparar. Um SIGTERM no próprio script, no meio do trabalho, não deixou processo, contêiner, volume nem rede.

**Não conferido:** um consumer que roda em seu próprio contêiner. Se o script precisar matar esse consumer, ele mata o comando `docker`, e o contêiner pode ficar. Ele também não confere as outras linhas do log, como os avisos.

**Tempo:** o script leva cerca de 25 segundos para um consumer, e os testes dele, cerca de 1 minuto. Eles rodam no CI depois dos testes do cliente Kafka, que eram os primeiros a terminar.

**Um limite que ninguém escreveu na hora:** 137 das 1.854 mensagens reais têm outros IDs, mas nenhum deles é outra linha do arquivo. Então só os exemplos do `records-v1.json` testam os IDs que mudam.

## Um teste que falhou uma vez na `main`

26/12/2026. O CI da `main` falhou depois do merge do pull request 71, que só tem textos. Foi o `test_the_right_client_passes`, do `check_run.py`: um cliente que tem de esperar 100 ms antes de uma nova tentativa pareceu esperar 41. A sessão de planejamento só tinha olhado o CI do pull request. Quem viu foi a sessão do consumer em Python.

**A causa, até onde se sabe, está no teste, e não no cliente.** O teste conta a partir de quando lê a linha do cliente, e não de quando o cliente a escreve. Se a leitura atrasa, a espera parece mais curta. O limite era de 50 ms, e dessa vez foram 59.

| O que foi rodado | A menor espera, vista pelo teste | A menor espera, pelo relógio do cliente |
|---|---|---|
| Uma máquina livre, 132 esperas | 0,6 ms a menos que o pedido | Nunca menos que o pedido |
| Uma máquina ocupada, 288 esperas | 12 ms a menos | Nunca menos que o pedido |
| A linha lida 60 ms depois, de propósito, 54 esperas | 60 ms a menos, com o mesmo erro do CI | Nunca menos que o pedido |

**O que não se sabe:** ninguém viu a leitura atrasada no próprio CI e, sem forçar, um atraso de 59 ms não apareceu aqui.

**A primeira correção estava errada.** Com um limite de 150 ms, um teste falhou: um cliente que não espera nada tinha passado. Isso mostrou um furo mais antigo na conferência. Ela procurava a primeira conexão depois da leitura da linha, e um cliente que não espera pode se conectar antes disso. Então ela pegava uma conexão posterior, ou nenhuma. Em uma máquina ocupada, a conferência que estava na `main` deixou passar esse cliente em 149 de 272 rodadas.

**A correção** tem duas partes. A conferência agora pega a próxima conexão pela ordem, e não pela hora. E o limite tem um nome, e é de 90 ms nos testes do CI, abaixo da menor espera. Com o cliente de verdade, na máquina que tem o compilador, ele continua em 50 ms. Em uma máquina ocupada, ela então recusou o cliente que não espera em todas as 152 rodadas, e nenhuma das 168 esperas do cliente certo. Com o cliente de verdade, ela ainda não rodou de novo. O cliente que falhou é um pequeno, em Python, que fica no lugar do cliente em Rattle só para testar o próprio teste.

### A mesma conferência, com o cliente de verdade

26/12/2026. Na máquina que tem o compilador, a conferência corrigida rodou com o cliente em Rattle: 39 de 40 casos passaram. O que falhou foi outro, `SIGTERM in the connect`, e de novo o erro estava no teste.

**O que aconteceu.** O caso enche a fila de um servidor, espera até ver o cliente tentando se conectar, e só então envia o SIGTERM. Ele não viu isso em 20 segundos. Enquanto isso, o cliente fez o que devia: desistiu depois de 10 segundos, tentou de novo e parou com o sinal.

**A causa.** O teste conta as conexões à espera em `/proc/net/tcp` antes de o cliente chegar, e procura uma contagem maior. Enquanto outras conexões vão e vêm, o Linux pode dar a mesma linha mais de uma vez. Então a primeira contagem fica alta demais, e o cliente nunca é visto. Na rodada que falhou, ninguém anotou a contagem: a causa combina com os tempos dela.

| O que foi rodado, sem nenhum cliente nosso | Resultado |
|---|---|
| 29.280 leituras da tabela, com 3 conexões à espera | 1.944 com linhas repetidas, e sempre as mesmas 3 conexões |
| O teste antigo, 5.040 vezes | 10 não viram a conexão nova |
| O teste corrigido, 6.720 vezes | Todas viram, e nenhuma antes da hora |

**A correção:** o teste compara quais são as conexões, e não quantas. Um teste novo repete as linhas de propósito, e falha sem ela. Com o cliente de verdade, o `check_run.py` passou então em 40 de 40 casos, e o `check_connect.py`, que usa a mesma função, em 51 de 51.

### O teste dessa conferência também estava errado

26/12/2026. O CI falhou mais uma vez, em um pull request que só tinha textos. Desta vez a conferência estava certa: ela recusou o cliente que não espera. Mas o teste dela procurava `took 0.` na mensagem, e ela dizia `took -0.001 s`. A nova conexão tinha chegado antes de a linha ser lida, o que a primeira correção tinha aprendido a aceitar, e o teste não. O erro é da sessão de planejamento, feito naquela mesma correção.

Em uma máquina ocupada, com 4 núcleos, o teste antigo falhou 5 vezes em 25, e o novo, 0 em 24. Agora ele procura a recusa, e não o número.

## O consumer em Go: a gravação no PostgreSQL

26/12/2026, em um contêiner na nuvem com 4 núcleos, com Docker e sem o compilador de Rattle. Como antes, o assistente leu os textos, e nada do código dos outros dois consumers.

**O que existe:** `go/internal/store` salva os records em partes, pelas regras das decisões 5, 35, 42, 43 e 47. A [decisão 51](../adr/0051-how-go-sees-postgresql.pt-BR.md) diz como ele usa o `pgx`. O programa e o Kafka ainda não existem.

**Os textos tinham duas lacunas,** e o mantenedor as fechou antes do código. As frases com `from OFFSET to OFFSET` não diziam quais eram os offsets. E nada dizia o que o log conta de uma parte já salva até o meio: ele conta a parte inteira, uma vez. As duas estão na [página do consumer](../consumer.pt-BR.md).

**A primeira execução** deu as tabelas que o arquivo compartilhado espera, em partes de 1, 7 e 1.000 records, e a regra dos IDs foi igual à de um modelo sem SQL em 150 históricos sorteados, depois de cada mensagem. Antes dela, uma segunda leitura do código tinha encontrado um erro: uma linha que já existia, duas vezes na mesma tentativa, pararia o consumer.

**O offset no meio de uma parte,** que a [decisão 42](../adr/0042-after-not-known-read-the-offset.pt-BR.md) só tinha pela leitura das regras, foi feito de verdade: um `COMMIT` espera, um segundo consumer lê o offset antigo e tem mais records, e então o primeiro termina. O segundo segue dali, e conta a parte inteira.

**Um `COMMIT` que fica sem tempo é salvo.** O `pgx` pede ao PostgreSQL que cancele, o PostgreSQL para de esperar o segundo servidor, e a linha está lá. Isso foi visto uma vez com um programa descartável, com um limite de 1 segundo, e depois em cada execução do teste que o repete, mais de 25. A tentativa seguinte lê o offset e encontra a parte salva. Para manter um `COMMIT` esperando, os outros testes passam por um intermediário que corta a conexão e não deixa passar nenhum pedido de cancelamento.

**Cada parte demorava mais que a anterior,** e nenhum teste viu: de 0,25 s nos primeiros 1.000 eventos a 1,92 s nos oitavos. Quem viu foi uma medição descartável. O índice estava lá, mas o PostgreSQL tinha guardado um plano de quando a tabela estava vazia. Agora o tempo fica entre 0,17 e 0,20 s, e um teste conta as linhas lidas sem índice.

**Quebrado de propósito:** 31 mudanças, uma de cada vez. A primeira rodada encontrou três buracos nos testes: uma dúvida que nunca termina, um sinal que chega antes da primeira parte e um offset de antes da parte. Cada um agora tem um teste, e 30 das 31 são vistas. A outra é o `COLLATE "C"`, pelo motivo que está [acima](#pull-request-2-a-migration). Duas das mudanças são o `WHERE` das versões e o do offset, e essas ficaram como testes.

**Testes que falharam, e por quê.** Todas as causas são conhecidas:

- **O `pg_stat_activity` ficou parado:** em uma transação, ele sempre dá a primeira resposta. O teste segurava uma tabela e perguntava na mesma conexão.
- **Testes sem relação falharam juntos** em duas das rodadas com o código quebrado. O Docker não tinha mais endereços: cada teste criava uma rede, e cabem cerca de 30. Um dos programas quebrados tinha terminado sem limpar nada, e deixou 12. Os testes agora usam a rede que o Docker já tem.
- **A ordem de um `map` do Go,** que é aleatória, decidia se um teste passava.

**Ainda não testado:** o PostgreSQL parado ou morto no meio de uma parte, e o Kafka. Os dois vêm com o programa.

**Tempo:** cerca de 40 minutos, com as quebras e os textos. A espera pelo mantenedor não conta.

## O consumer em Python ficava mais lento a cada parte

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. A sessão do consumer em Go achou isso no próprio código, a sessão de planejamento mediu no de Python, e o mantenedor pediu o conserto. O código em Go não foi lido, só a [decisão 51](../adr/0051-how-go-sees-postgresql.pt-BR.md).

**O problema:** o PostgreSQL lia a tabela `earthquakes` inteira a cada evento. Nenhum dado errado foi visto. O risco é um tópico grande lido de novo: uma parte poderia passar do seu limite de 8 segundos e ser tentada de novo sem fim. Ninguém fez isso acontecer.

Dez partes de 1.000 eventos novos, em uma conexão, cada rodada com um PostgreSQL próprio e nada mais rodando:

| | A primeira parte | A última parte | Linhas lidas sem índice |
|---|---|---|---|
| Antes, 2 rodadas | 0,30 e 0,33 s | 2,27 e 2,13 s | 200.019.910 |
| Depois, 2 rodadas | 0,21 e 0,17 s | 0,21 e 0,20 s | 0 |

**O conserto** está na [decisão 48](../adr/0048-how-python-sees-time-and-errors.pt-BR.md): a sessão tem o `enable_seqscan` desligado, e a regra dos IDs procura as suas linhas por arrays. Cada um sozinho também foi medido:

- **Só o `enable_seqscan` desligado:** nenhuma linha é lida sem índice, e continua lento. O `JOIN` lê o índice inteiro, 94.755.837 linhas.
- **Só os arrays:** depende do que o PostgreSQL sabe da tabela quando faz o plano. Com uma tabela nunca usada, foi rápido. Com uma vazia depois do `ANALYZE`, ou uma com 5 eventos, ficou lento de novo. A primeira medição daqui só mostrou o caso rápido, e não batia com a da sessão de planejamento.

**Uma terceira causa, que ninguém tinha visto.** Com os dois consertos, e uma tabela que tinha 5 eventos no começo, o índice dos IDs trocados era lido inteiro a cada evento: 1.797.000 linhas em 6.000 eventos, e mais a cada ID trocado. O tempo ainda não mostrava isso. O motivo era um `IS NOT NULL` na regra dos IDs, a mesma condição que o índice tem. Ele não era necessário, e saiu.

**O teste conta as linhas,** por um índice ou não, em 1.000 eventos depois de uma tabela pequena: cerca de 3 para cada evento, com um limite de 10. Cada conserto foi desfeito, um de cada vez:

| O que foi desfeito | Linhas lidas |
|---|---|
| O `enable_seqscan` desligado | 2.022.000 |
| Os arrays | 1.158.172 |
| A saída do `IS NOT NULL` | 52.100 |

**O resultado não mudou:** as tabelas dos exemplos compartilhados, os 150 históricos aleatórios dos IDs contra o modelo, e o `compare_consumers.py` com o consumer em Python.

**Não testado:** uma tabela com mais de 10.000 eventos, e um tópico grande o bastante para passar do limite de tempo.

**Tempo:** cerca de 15 minutos, com as medições e os textos.

## O cliente Kafka nas quedas, e o caso que ninguém tinha previsto

26/12/2026, no mini PC. A `librdkafka` tinha falhado em quedas do Kafka ([issue 70](https://github.com/nielsencampos/rattle-streaming-poc/issues/70)). O mantenedor pediu a contraprova: as mesmas quedas, com o cliente em Rattle, que não a usa.

### A medição

Uma queda de cada vez, sem mais nada rodando, e com o cliente como ele estava na `main` (`bcf6eea`). Depois de cada uma, o arquivo dele foi comparado com o que o `kafka-dump-log.sh` diz do log. Metade das quedas pegou o cliente lendo, e metade esperando records novos.

| Queda | Quantas | Voltou sozinho | A volta mais demorada |
|---|---|---|---|
| Kafka morto | 30 | 30 | 15,31 s |
| Kafka parado | 30 | 30 | 4,74 s |
| Kafka morto, anunciado como `127.0.0.1` | 10 | 10 | 15,22 s |
| Kafka morto, anunciado como `localhost` | 10 | 10 | 15,21 s |
| Um broker falso com o erro 5, sem broker e sem líder, sumido por 2 s, com a máquina livre | 30 | 30 | 1,01 s |
| O mesmo, com a máquina ocupada | 30 | 30 | 1,03 s |

**Nas 140 quedas, nada se perdeu e nada se repetiu.** O tempo de um Kafka de verdade conta desde que ele é iniciado. Ele precisou de até 12,6 desses segundos para ficar pronto depois de morto, e o cliente voltou no máximo 3,0 segundos depois disso. No broker falso, o tempo conta desde que ele volta a responder.

**O controle do broker falso:** em 2 rodadas à parte, o `strace` viu os bytes exatos da resposta sem broker chegarem ao cliente. Nas 2 rodadas sem essa resposta, o cliente não escreveu a linha dela.

**O que ter em mente:**

- As quedas também usam a `librdkafka`: um producer o tempo todo e, depois da queda, um consumer que lê o log por um momento. Nenhum outro cliente estava rodando.
- Uma das três rodadas de mortes e paradas foi na rede do host. As outras passaram pelo proxy do Docker.
- O broker falso aceita as conexões e as derruba. Ele não as recusa.

**Não medido:** a `librdkafka` nas mesmas quedas nesta máquina, outras versões do Kafka, mais de um broker, uma queda de energia, uma rede de verdade e execuções longas.

### O caso que ninguém tinha previsto

Uma rodada extra, que ninguém tinha pedido, mudou um número do broker falso: nenhum erro no lugar do erro 5. O cliente parou de vez, e o programa de teste dele só dizia `another fault`.

**A prova estava certa, e a regra não.** O cliente fez o que a especificação diz: para se não houver exatamente um broker. A regra foi feita para um cluster com mais de um, e ninguém pensou em nenhum. O código do Kafka 4.4.0 permite uma lista vazia sem erro por um tempo muito curto, então uma queda que passa sozinha poderia deixar o cliente parado. O mantenedor decidiu que ele tenta de novo ([decisão 52](../adr/0052-no-broker-and-no-error.pt-BR.md)).

**Um Kafka de verdade não foi visto fazendo isso.** Ele foi congelado por 20 segundos com `docker pause`, 8 vezes, com 4.000 perguntas à espera dele em cada uma. O próprio log dele diz que ele foi marcado como indisponível em todas, e o cliente voltou em todas. Todas as 32.000 respostas tinham um broker. As duas primeiras versões desta experiência estavam erradas: uma não perguntava nada que o Kafka pudesse ler, e a outra perguntava tarde demais.

**A mudança** é uma linha da especificação e uma do código. As três leis vieram antes, e com elas o código antigo foi recusado.

**Quebrado de propósito:** 9 mudanças, todas recusadas.

| O que foi mudado | Quem recusou |
|---|---|
| O código: o antigo, qualquer número de brokers, só um broker, um limite de 60 segundos, e também outro líder | A prova do código |
| O código e a especificação, com o mesmo erro: qualquer número de brokers, um limite de 60 segundos, e também outro líder | As três leis |
| A especificação sem o `import` de `zero`, que aí seria qualquer número | O próprio verificador, e as leis |

**Testado:** o `check_run.py` tem 5 casos novos, e agora são 45. Sem broker e sem erro, com o líder -1 e com o líder 1, o cliente antigo para e o novo continua do mesmo offset. Com 8 dessas respostas seguidas, as esperas crescem até 5 segundos, e um SIGTERM encerra a última. Dois brokers, ou outro líder, continuam parando o cliente. O `check_kafka.py` tem o Kafka congelado, e agora são 15 casos. O programa de teste diz o motivo.

**Não provado:** que o Kafka nunca dê essa resposta por outro motivo. Nesse caso o cliente tenta para sempre, e só os eventos dele dizem isso.

### O Kafka congelado falhou no CI

26/12/2026. Depois do merge da `main` neste pull request, o CI falhou no caso do Kafka congelado: `Kafka never marked the broker as unavailable`. O cliente, que no CI é o pequeno em Python, tinha voltado, sem perder nem repetir nada.

**O erro estava no teste.** Ele exigia do Kafka algo que o Kafka nem sempre faz, e que nenhum cliente decide.

| Onde o Kafka ficou congelado por 20 s | Vezes | Marcado como indisponível |
|---|---|---|
| O mini PC, na experiência acima | 8 | 8 |
| A sessão de planejamento, sem nenhum cliente nosso | 12 | 10 |
| O mini PC, com o cliente em Rattle e o teste corrigido | 18 | 18 |

**A causa provável** é a ordem de duas coisas quando o Kafka descongela: o `heartbeat` do broker, e a checagem do atraso dele. Se o `heartbeat` vem primeiro, não há atraso para marcar. Isso não foi confirmado.

**A correção:** quantas vezes ele foi marcado é agora uma nota do caso, e não uma falha. Que o cliente volte, sem perder nem repetir nada, continua obrigatório. Nas 18 rodadas, ele voltou. Um Kafka que não é marcado não apareceu no mini PC, então ali o cliente em Rattle não foi visto com um.

## O consumer em Go: o Kafka e o programa

26/12/2026, em um contêiner na nuvem com 4 núcleos, com Docker e sem o compilador de Rattle. Como antes, o assistente não leu o código dos outros dois consumers.

**A biblioteca foi escolhida pelas quedas.** A `franz-go` passou por 15 de um Kafka real antes do plano, e nenhum leitor ficou para trás. A [decisão 53](../adr/0053-how-go-reads-kafka.pt-BR.md) tem os números, e o que a biblioteca faz que as nossas decisões não querem.

**O que o mantenedor mudou no plano:** um leitor parado só encerra o programa depois de duas perguntas seguidas, e as marcas de transação não podem parecer records que esperam. Os dois casos têm um teste.

**Um limite que nunca acabaria.** A primeira versão parava por um tópico que falta depois de 60 segundos, pela leitura do código. O teste esperou sem fim: cada vez que a nossa própria espera por records acabava, a biblioteca dava isso como um erro, e a conta recomeçava. A pergunta que ia confirmar tinha outro problema: a biblioteca pergunta de novo sozinha pelo fim de um log que não existe, e nunca diz que o tópico falta. Agora ela pergunta pelo tópico, pelo nome.

**Um índice lido inteiro.** O consumer em Python achou, no pull request 75, que uma condição da regra dos IDs fazia o PostgreSQL ler um índice inteiro para cada evento, e a sessão de planejamento mediu o mesmo aqui. A [decisão 51](../adr/0051-how-go-sees-postgresql.pt-BR.md) dizia que desligar o `enable_seqscan` bastava, e não bastava. O primeiro teste para isso não viu a condição voltar: nenhum evento dele tinha trocado de ID, então esse índice estava vazio. Agora metade dos eventos tem outro ID.

**A frase do offset** agora tem o offset de antes da parte, mesmo depois de um no meio dela.

**Com servidores reais:** o PostgreSQL parado e morto no meio de uma parte, duas vezes cada; o Kafka morto duas vezes e parado uma, com o consumer lendo; o programa morto até 8 vezes; um sinal em cinco momentos; uma senha errada, com uma tentativa; outro log; e um tópico recriado. Nenhum evento faltou nem se repetiu.

**O que só um olhar no log real mostrou:** com o Kafka congelado, o programa levava 2 segundos para sair, todos para fechar a biblioteca. Depois de uma gravação lenta, isso podia passar dos 10 segundos do `docker stop`. Agora ele espera meio segundo.

**Um teste que falhou uma vez** mostrou um defeito do programa. Enquanto ele fechava a biblioteca, um aviso saiu depois da última linha, que tem de dizer por que o programa parou ([decisão 44](../adr/0044-when-docker-starts-it-again.pt-BR.md)). A biblioteca avisa de uma conexão a partir de uma goroutine própria, e ela foi mais lenta com a máquina ocupada. Agora nada mais é avisado desde o momento em que o fechamento começa.

**A primeira execução do CI falhou,** no teste que mata o programa: depois de 8 mortes, nada estava salvo. O defeito era do teste. Ele matava no máximo 0,9 s depois do começo de uma transação, e um computador ocupado leva mais que isso para cada parte. Com 50 processos disputando o processador, 6 de 8 vidas também não salvaram nada aqui. E a transação que o teste via era, às vezes, a que o programa anterior tinha deixado. A sessão de planejamento teve a mesma falha. Agora metade das vidas só termina depois que o offset avança, e as outras no meio da primeira parte, depois que a transação do programa anterior some. Passou 3 vezes em 3 com aqueles 50 processos.

**Quebrado de propósito:** 22 mudanças no leitor e no programa, uma de cada vez. A primeira rodada não viu uma, a espera para fechar a biblioteca. Agora ela tem um teste, e todas são vistas.

**Os consumers em Python e em Go foram comparados** pelo `scripts/compare_consumers.py`, um depois do outro: os exemplos, uma semana de terremotos reais e a versão desconhecida. Cada coluna de cada tabela, as recusas, a contagem e a última linha foram iguais, entre si e ao que se espera.

**Não testado:** uma cota, um CRC errado, uma queda de energia, o Docker iniciando o programa de novo e a biblioteca muda por si só, o que nunca foi visto.

**Tempo:** cerca de 90 minutos, com as quebras e os textos, sem as medições do plano.

## O decodificador das mensagens

25/12/2026, no mini PC, com o compilador. `rattle/event` transforma os bytes de um record nos campos da versão 1, ou diz que eles são malformados ou de outra versão. A [decisão 50](../adr/0050-the-proof-is-against-how-a-message-is-written.pt-BR.md) tem as três respostas e o que está provado. O mantenedor aprovou a especificação antes de qualquer código. O assistente leu só os textos e os exemplos, e nada do código do producer nem dos outros consumers.

**A definição diz como uma mensagem é escrita, e não como é lida.** A prova passa por uma segunda definição, que lê, e mostra que as duas concordam nos dois sentidos. O laço dos outros IDs não precisou de nenhuma prova à mão.

**O que apareceu nos textos:** a decisão 12 e a página do formato diziam que o mesmo código podia ler as strings do cliente Kafka. Não pode, porque para o Kafka um tamanho de -2 também é nulo.

**UTF-8 contra o Python.** 413 linhas, escritas pelo `scripts/rattle_testdata.py`, dizem quais últimos bytes o Python aceita depois dos primeiros. O `decode` tenta todos os 256 em cada linha, 105.728 textos no total, e deu a mesma resposta em todos.

**Quebras de propósito.** 24 mudanças só no programa: a prova recusou todas. Depois, 4 com o mesmo erro também na definição que lê, e que a definição que escreve não consegue dizer: um tamanho de -2 como nulo, uma flag desconhecida ignorada, um número que falta e não é 0, e o último ID perdido. A prova também recusou essas. As últimas 10 tinham o erro no programa e nas duas definições, e a prova aceitou todas:

| O mesmo erro em tudo | Quantos testes falharam |
|---|---|
| Latitude e longitude trocadas | 7 |
| `updated` e `time` trocados | 7 |
| `place` e `magnitude_type` trocados | 8 |
| `event_type` e `status` trocados | 8 |
| As duas flags trocadas | 4 |
| Um número que falta é -1 | 2 |
| Uma string nula tem tamanho -2 | 4 |
| O UTF-8 não é conferido | 5 |
| A versão 0 é malformada | 2 |
| O número da versão desconhecida se perde | 2 |

**Duas das 24 estavam erradas no começo:** o build falhou porque a cópia mudada não compilava, e não porque a prova a recusou. Elas foram feitas de novo.

**Tempo:** cerca de 20 minutos do primeiro arquivo aos textos, com umas 16 tentativas da prova. A especificação não foi cronometrada.

## O validador

26/12/2026, no mini PC, com o compilador. `check`, em `rattle/event`, diz o que fazer com um record: salvar o evento, recusá-lo por um dos 18 motivos, ou parar. A [decisão 54](../adr/0054-each-defect-is-defined-alone.pt-BR.md) tem as respostas e o que está provado. O mantenedor aprovou a especificação antes de qualquer código, e ela foi compilada sozinha primeiro: nada precisou mudar. O assistente não leu nada do código dos outros consumers.

**A definição diz cada defeito sozinho, e a ordem deles à parte.** A prova passa por uma segunda definição, que encontra o primeiro defeito, e mostra que ele é o da primeira definição.

**Uma lacuna no arquivo compartilhado:** nenhum record do `testdata/records-v1.json` tem o `time` do terremoto exatamente em um limite. Os testes em Rattle agora tentam os dois limites de cada número, e um a mais de cada lado. O arquivo não mudou, porque é dos três consumers.

**Quebras de propósito.** 67 mudanças, cada uma em uma cópia:

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram |
|---|---|---|---|
| Só no programa | 38 | 38 | 0 |
| Também na definição que encontra | 5 | 5 | 0 |
| Também na especificação inteira, ou nos textos dos motivos | 24 | 1 | 23 |

A primeira linha tem a chave e o horário do record olhados antes da versão, cada um sozinho e os dois juntos.

Na última linha, a prova recusou latitude e longitude trocadas. Os limites de um `Event` são provados a partir de uma lista escrita à parte, e uma longitude não cabe nos de uma latitude. Ela aceitou todas as outras, como tem de ser:

| O mesmo erro em tudo | Quantos testes falharam |
|---|---|
| Um limite errado por um, 9 mudanças: os dois anos, a latitude, a longitude, os dois da profundidade, os dois da magnitude e os bytes do ID | 2 a 8 em cada |
| `time` antes de `updated` | 2 |
| Longitude antes de latitude | 2 |
| O caractere zero antes de um ID longo | 1 |
| O horário do record antes da chave | 5 |
| O caractere zero não procurado em um dos textos, 7 mudanças | 1 em cada, e 2 em `other_ids` |
| O caractere `0` procurado no lugar dele | 8 |
| `place` e `magnitude_type` trocados | 30 |
| Os textos de dois motivos trocados | 4 |

**Duas mudanças estavam erradas no começo.** Um ID vazio depois de um longo não muda nada, porque nenhum ID é os dois. E latitude e longitude foram trocadas primeiro só em uma parte dos lemas. A primeira foi substituída, a segunda foi completada, e todas foram rodadas de novo.

**Tempo:** cerca de 50 minutos do primeiro arquivo ao fim das mudanças, com umas 18 tentativas da prova. A especificação não foi cronometrada.

## O horário do terremoto exatamente nos limites

26/12/2026, no mini PC. Isto fecha a lacuna que [o validador](#o-validador) encontrou. O `testdata/records-v1.json` tem mais dois records, os dois salvos: um terremoto no primeiro milissegundo do ano 1, e um no último milissegundo do ano 9999. São 98 no total, e o consumer agora para no offset 96. Os três consumers aceitaram os records novos, e nada no código deles mudou.

**Quebras de propósito:** os limites do horário do terremoto, e só dele, cada um errado por um, em cópias dos consumers em Python e Go. Os testes compartilhados rodaram com o arquivo novo e com o antigo, e deram o mesmo nas duas linguagens:

| A mudança | Com o arquivo antigo | Com o arquivo novo |
|---|---|---|
| O primeiro ano começa 1 ms depois | Não viram | Viram |
| O primeiro ano começa 1 ms antes | Viram | Viram |
| O último ano termina 1 ms antes | Não viram | Viram |
| O último ano termina 1 ms depois | Viram | Viram |

Com o arquivo novo, os testes das tabelas também viram as quatro.

## O cliente pede para não ler tabelas inteiras

26/12/2026, no mini PC, com o compilador. O SQL do consumer precisa do `enable_seqscan` desligado na sessão dele, como em Python e Go, e o cliente em Rattle não conseguia. Agora ele pede isso na primeira mensagem, se o programa quiser. A [decisão 55](../adr/0055-the-client-asks-not-to-read-whole-tables.pt-BR.md) tem as opções e o que está provado.

**Os bytes são os da libpq,** que tem o jeito dela de pedir, capturados com um PostgreSQL 19 de verdade. Sem pedir nada, a mensagem é a de antes.

**Em um PostgreSQL 19 de verdade,** `current_setting('enable_seqscan')` dá `off` na sessão que pediu, também depois de uma transação, e `on` nas outras. O usuário dessa sessão não é dono de nenhuma tabela.

**Quebras de propósito.** 13 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou em tudo:

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram |
|---|---|---|---|
| Só no programa | 7 | 7 | 0 |
| Também na especificação | 6 | 0 | 6 |

| O mesmo erro nos dois | Os bytes da libpq | O PostgreSQL de verdade |
|---|---|---|
| A opção quando ninguém pede, e nenhuma quando alguém pede | Viram | Viu |
| `on` no lugar de `off` | Viram | Viu |
| O nome da configuração com uma letra errada | Viram | Viu: `42704`, e nenhuma conexão |
| A opção depois do nome do programa | Viram | Não viu: a ordem não muda nada ali |
| O cliente nunca pede | Não viram | Viu |
| O cliente pede o contrário do que o programa quer | Não viram | Viu |

Os dois últimos são erros do cliente, e os bytes da libpq só testam a mensagem. Então cada um dos dois testes vê algo que o outro não vê.

**Uma meta ficou aberta no começo,** depois do `if` que põe a opção. Uma função pequena, só para isso, a fechou, sem mudar a especificação.

## Uma parte que ficou sem tempo nos testes em Go

26/12/2026, em um contêiner na nuvem com 4 núcleos. O CI da `main` falhou depois do merge do pull request 81, que não muda nada em `go/`. Foi o `TestLargePart`, com `timeout: context deadline exceeded`: uma parte não terminou nos 8 segundos do programa.

**A causa provável** é o número de testes ao mesmo tempo. A sessão de planejamento mediu uma parte de 1.000 records: 0,3 s com o teste sozinho, e até 2,5 s com todos, em mais de 40 contêineres. O CI leva quase o triplo do tempo, e aquela foi a execução mais lenta de seis. Ninguém viu a falha de novo, então a causa não está confirmada.

**A correção está nos testes, e o programa continua com os seus 8 segundos.** Os testes que não são sobre o limite agora têm um de um minuto, e um teste guarda os 8 do programa. Nenhum teste é repetido sozinho.

**A mesma dependência estava em mais lugares,** todos nos testes:

- Alguns limites de 1 a 3 segundos, que existem para acabar, também tinham de bastar para o que vem antes da espera. Agora eles têm 5.
- O leitor do Kafka contava 1 segundo sem nada em testes que não são sobre isso. Uma resposta lenta pareceria uma biblioteca muda.
- O teste do Kafka congelado comparava o tempo do fechamento com um número fixo. Uma versão que comparava dois fechamentos lado a lado falhou duas vezes nas execuções completas, também depois que a primeira explicação foi corrigida. Pelo código, a biblioteca só leva aquele segundo se tem uma sessão de leitura aberta com o Kafka, e não se sabe por que às vezes não tinha. O teste não depende mais disso: ele tem uma biblioteca que nunca termina de fechar, e nenhum Kafka.

**Duas conferências tinham ficado folgadas demais,** e a sessão de planejamento descobriu isso quebrando o programa de propósito. Com 20 s para a biblioteca fechar, o teste ainda passava, porque esperava até 90 s. Com a parada 15 s atrasada depois de um sinal, outro passava, porque aceitava 30 s. Os dois agora aceitam 5 s, o que cabe nos 10 do `docker stop`, e o meio segundo da biblioteca também é conferido. Com as mesmas duas quebras, os testes agora falham.

**O que ficou como está:** os testes do programa inteiro usam os 8 segundos, porque o próprio programa tenta de novo uma parte que fica sem tempo. Eles só falham se nenhuma parte couber nisso.

**Menos contêineres também é mais rápido.** A execução inteira em Go, com cada número de testes simultâneos por pacote:

| `-parallel` | Contêineres ao mesmo tempo, no máximo | Tempo total de cada execução |
|---|---|---|
| 16, como era | 40 | 132 e 122 s |
| 8 | 34 | 121 e 126 s |
| 6 | 28 | 117 s |
| 4 | 20 | 109, 109 e 119 s |
| 3 | 16 | 115 e 111 s |
| 2 | 12 | 103, 113 e 104 s |
| 1 | 6 | 157 s |

Agora é 2. Com 16, a parte mais lenta do `TestLargePart` levou 2,1 e 2,0 s, em duas execuções. Com 2, levou 0,4 e 0,3 s. No CI, as 10 execuções que passaram com 16 levaram de 2 min 13 s a 3 min 45 s, com média de 2 min 52 s. As 6 primeiras com 2 levaram de 2 min 9 s a 3 min 20 s, com média de 2 min 38 s. O tempo muda muito de uma máquina do CI para outra, e são poucas execuções para afirmar que ali ficou mais rápido.

**Tempo:** cerca de 50 minutos, quase todos nas medições.

## O SQL do consumer em Rattle

26/12/2026, no mini PC, com o compilador. `rattle/consumer` transforma os registros de uma parte nos comandos da transação dela, sem IO. O mantenedor aprovou a especificação antes de qualquer código. O assistente escreveu o SQL a partir das decisões e do modelo de dados, sem ler o do Python e o do Go. A [decisão 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md) tem o que está provado e o que não está.

**As tabelas,** com um PostgreSQL 19 de verdade e o programa provado, em 18 segundos: 36 de 36 casos. Os registros compartilhados deixam as linhas certas em partes de 1, 7 e 1.000, e 150 históricos aleatórios dos IDs, com 12 mensagens cada, concordam com um modelo que não tem SQL.

**Linhas lidas por evento,** em 1.000 eventos. O programa mantém a conexão, então os planos dele são os dos primeiros comandos:

| A tabela | Linhas lidas |
|---|---|
| Vazia quando os planos foram feitos | 4,6 |
| Pequena, e analisada | 4,7 |
| Vazia, e depois 20.000 terremotos vieram por outra conexão | 4,6 |
| Pequena, analisada, e depois os mesmos 20.000 | 4,7 |

**Em duas das primeiras execuções, uma das duas primeiras tabelas deu 6,2 ou 6,5,** e o erro era do script. O PostgreSQL publica o que cada conexão leu com algum atraso, e o script tinha lido tabelas inteiras, para conferir, na mesma conexão que contava. As linhas dele pareciam então linhas do programa. Com o script como estava, 3 de 3 execuções deram 6,1 ou 6,2. Com `pg_stat_force_next_flush()` antes de cada contagem, 3 de 3 deram 4,6, e a diferença foi exatamente as 1.636 linhas que o script tinha lido. O script agora faz isso.

**Quebras de propósito.** 35 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou em tudo:

| Onde estava o erro | Quantas | A prova recusou | Só as tabelas viram | Ninguém viu |
|---|---|---|---|---|
| Só no programa | 13 | 13 | 0 | 0 |
| Só no SQL | 17 | 0 | 17 | 0 |
| Também na especificação | 5 | 1 | 4 | 0 |

- **`occurred_at` e `updated_at` trocados** no programa: a prova recusou. Trocados no SQL, ou também na especificação: as tabelas viram.
- **Uma versão antiga que toma o lugar de uma nova,** e **o offset sem o `WHERE`:** as tabelas viram os dois.
- **O offset antes dos eventos,** também na especificação: o lema que diz que ele é o último comando recusou. Só as tabelas não conseguiriam ver, porque tudo é uma transação. O número do comando que falhou mostra.
- **Dois erros que deixam as tabelas certas** só foram vistos pela contagem das linhas: um `join` no lugar de um array, e uma busca que nenhum índice serve. Cada um leu mais de 260 linhas por evento.
- **A ordem dos IDs sem o `COLLATE "C"`** ninguém viu no começo, porque o nosso banco já tem essa ordem. Os 150 históricos agora rodam em um banco criado com a ordem do inglês, em que `a` vem antes de `B`, e eles veem.

**Uma das 13 estava errada no começo:** o build falhou porque a cópia tinha perdido um laço que o invariante dela cita, e não pela especificação. Ela foi feita de novo.

**A ordem dos registros veio depois de uma revisão.** O texto de `rows` dizia que os registros vêm em ordem, mas o contrato não exigia isso, então quem chama poderia fazer o offset voltar sem nenhuma reclamação. Agora o contrato exige. O que `rows` faz não mudou. Dois lugares tiveram de mudar: um teste em Rattle, e um caso de `scripts/check_sql.py` que mandava um offset menor que o do banco.

Mais 10 quebras de propósito, todas recusadas pela prova, e duas cópias certas, que passaram:

| Onde estava o erro | O primeiro offset não é menor que o do banco | Os offsets crescem | Nenhum vem duas vezes |
|---|---|---|---|
| Na especificação, que deixa de exigir | Recusou | Recusou | Recusou |
| No programa de teste, que deixa de conferir | Recusou | Recusou | Recusou |
| Em quem chama com os registros errados | Recusou | Recusou | Recusou |

A décima é o programa de teste sem nenhuma conferência. Uma especificação que aceita o mesmo offset duas vezes teria passado no começo. Um lema novo, de que todo registro vem depois de todos os anteriores, é o que a recusa.

## As configurações, com as mesmas regras nos três consumers

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. A página do consumer dizia quais são as variáveis, e não o que cada uma aceita. Por isso os consumers em Python e em Go, cada um escrito a partir dos textos, tinham preenchido a lacuna de dois jeitos:

| O valor | Python | Go, antes |
|---|---|---|
| `TREMOR_TOPIC` só com `.` ou `..`, que o Kafka recusa | Recusado | Aceito |
| Uma porta como `000009092` | Recusada | Aceita, como 9092 |
| As frases de uma senha que falta, de uma errada e de um tópico errado | As dele | As dele |

**As regras e as frases exatas** agora estão na [página do consumer](../consumer.pt-BR.md#configuração), no lugar de `VARIABLE WHY`. As frases são as do consumer em Python. O `testdata/settings-v1.json` tem valores bons e errados de cada variável, e o que tem que sair. Os testes dos dois programas passam por todos, e um teste compara as frases dele com a página nos três idiomas. O consumer em Rattle ainda não tem configurações, e vai ler o mesmo arquivo.

**No producer,** uma `TREMOR_KAFKA_PORT` vazia dava o endereço `localhost:`, sem porta. Agora ela conta como ausente, como a página diz.

**A página também diz duas coisas que os dois programas já faziam:** um problema com o Kafka sai uma vez para cada tipo de erro em uma queda, e de novo a cada 30 segundos; e o `trying again` vale também para um PostgreSQL que não está lá no início.

**Estragado de propósito:** cada limite, caractere, valor padrão, frase e a ordem da conferência, um de cada vez, 46 vezes no Python e 42 no Go. Os testes viram todas.

## O consumer em Go confere a ordem dos records

26/12/2026, em um contêiner na nuvem com 4 núcleos. O de Python já conferia cada record, e o de Rattle prova isso. O de Go acreditava na biblioteca. Agora um offset que volta o faz parar, sem nada daquela entrega salvo ([decisão 53](../adr/0053-how-go-reads-kafka.pt-BR.md)).

**O que ele não vê:** pelo código, a própria `franz-go` deixa de fora um record com offset menor que o que ela espera. Um offset repetido em um lote nunca chega à nossa conferência. Ela serve para uma biblioteca que entrega de novo o que já deu, o que nunca foi visto.

**Testado:** um offset que se repete e um que volta, em uma entrega e de uma para a outra, também em marcas de transações reais, e lacunas que passam.

**Quebrado de propósito,** de três maneiras: sem a conferência, com uma que aceita o mesmo offset duas vezes e com uma que recusa lacunas. Os testes viram todas.

**Nenhum alarme falso nas quedas.** Cada um de três brokers reais foi morto duas vezes e parado duas vezes, com 8 leitores e records chegando até a hora da queda. Nas 12 quedas, todos os leitores receberam todos os records, em ordem: cerca de 80.000 em cada broker. Isso rodou uma vez.

**Tempo:** cerca de 25 minutos.

## As decisões do programa em Rattle

26/12/2026, no mini PC, com o compilador. O programa do consumer está dividido em cinco partes, cada uma com o seu pull request. Esta é a primeira: o que fazer em seguida, sem IO. A [decisão 57](../adr/0057-the-database-and-the-client-have-two-offsets.pt-BR.md) tem as regras e o que está provado.

**Primeiro, um rascunho que não foi para a `main`.** A função que salva precisa guardar uma conexão com o PostgreSQL entre duas chamadas, e o cliente do Kafka só empresta o programa a ela. Uma conexão tem de ser fechada exatamente uma vez, e o compilador recusa um programa que esquece alguma. Ninguém tinha tentado as duas coisas juntas aqui. Cabe: a função tira a conexão, usa, e devolve o que sobrou. A prova diz que o lugar está vazio nesse momento, então nenhuma conexão se perde ali. Um contrato com as chamadas de sistema diz que cada vez usa a conexão que tem, ou abre uma nova só se não tiver nenhuma.

- **Quebras de propósito:** 8 mudanças, todas recusadas. O compilador recusou 4: a última conexão esquecida, fechada duas vezes, nunca tirada, e uma nova aberta por cima da antiga. A prova recusou as outras 4.
- **Com um Kafka e um PostgreSQL reais:** duas execuções, cada uma com a conexão cortada 3 vezes e o PostgreSQL morto uma vez. O `strace` viu 11 conexões, também as recusadas, cada uma fechada uma vez, e nenhum `close` de algo que já estava fechado.

**As decisões,** quebradas de propósito: 17 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou.

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram | Ninguém viu |
|---|---|---|---|---|
| Só no programa | 11 | 11 | 0 | 0 |
| Também na especificação | 6 | 3 | 3 | 0 |

- **A prova recusou,** também com a especificação mudada: uma parte dada como salva com um offset além do fim dela, um registro a mais contado como salvo, e o próximo offset dito ao cliente com registros por salvar.
- **Só os testes viram,** com a especificação mudada: uma recusa de outro log que é ignorada, um último registro comparado sem a chave, e uma parte jogada fora quando o registro seguinte é de uma versão desconhecida.

**Quatro das recusas não valeram no começo.** A mudança só tinha tirado um nome que a prova usava, então o build falhou pelo motivo errado. Elas foram feitas de novo, com a prova adaptada. Três continuaram recusadas, ou se mostraram impossíveis. A quarta, a da parte jogada fora, passou na prova, e os testes viram.

## As configurações e as frases do consumer em Rattle

26/12/2026, no mini PC, com o compilador. A segunda parte do programa, ainda sem IO: o que ele lê do ambiente e o que escreve no log. As regras e as palavras são as da [página do consumer](../consumer.pt-BR.md).

- **As configurações estão provadas.** O que é aceito é sempre bom, seja o que for que o ambiente tenha: uma senha que não está vazia e só tem ASCII imprimível, um tópico de 1 a 249 caracteres permitidos, e portas de 1 a 65535. Se mais de uma estiver errada, a primeira da página dá o erro, e o erro nunca tem o valor.
- **Os números do log estão provados:** são os que deveriam ser, em dígitos decimais. A biblioteca do Rattle já diz quais são.
- **As palavras são testadas, e não provadas.** Um script pega cada frase da página e escreve um teste para ela, como faz com os 66 casos de `settings-v1.json`. Se alguém mudar a página, ou acrescentar uma frase, um teste em Python falha até que a do Rattle acompanhe.
- **De um erro do PostgreSQL, só sai o código,** se ele tiver 5 letras maiúsculas ou dígitos. Se não, o log diz `connection` no lugar dele. Essa conferência está provada. Que nada mais do servidor sai está testado, com um erro que tem uma senha no texto.

Quebras de propósito: 28 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou.

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram | Ninguém viu |
|---|---|---|---|---|
| No programa, onde há prova | 13 | 13 | 0 | 0 |
| Nas palavras, que não são provadas | 9 | 0 | 9 | 0 |
| Também na especificação | 6 | 3 | 3 | 0 |

- **A prova recusou,** também com a especificação mudada: a porta 0, um tópico de 250 caracteres e uma senha que não é ASCII. O lema que diz o que são configurações boas tem esses limites.
- **Só os testes viram,** com a especificação mudada: um tópico chamado `..`, uma porta de 6 dígitos e um código com letras minúsculas. Nenhum lema tem essas regras, que vêm da página.

**Um teste que falhou uma vez, e não por causa disto.** Em uma das execuções completas de Python, `test_the_rule_of_the_ids_uses_the_index` falhou, e depois passou em todas as outras. Ele pergunta ao PostgreSQL como executaria o SQL do consumer em Python em uma tabela vazia. Se a limpeza automática do PostgreSQL, chamada `autovacuum`, passar antes pela tabela vazia, o plano muda para outro índice. A sessão de planejamento achou a causa e a reproduziu com a limpeza real. O SQL dos consumers em Go e Rattle não tem isso. O teste não mudou aqui.

## A regra dos IDs no Python, corrigida de novo

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. A sessão de planejamento mediu o comando dos IDs no consumer em Python, e ele ainda podia ler um índice inteiro a cada evento. O mantenedor decidiu que os três consumers usam o do Rattle, na [decisão 58](../adr/0058-one-command-for-the-rule-of-the-ids.pt-BR.md).

**A causa é o momento do plano.** O PostgreSQL guarda o plano de um comando que se repete, e o faz com o que sabe da tabela naquele momento. Com quase nenhuma linha, dois índices parecem custar o mesmo, e ele pegava o errado: todo o `earthquakes_pkey`, para procurar quem aponta para um ID. As linhas lidas em 1.000 eventos, sem nada limpando a tabela no meio:

| A tabela quando a sessão começa | O comando de antes | O do Rattle |
|---|---|---|
| Nova | 3.297 | 3.297 |
| Vazia, depois do `VACUUM` ou do `ANALYZE` | 3.297 | 3.297 |
| 1 linha, depois do `ANALYZE` | 554.198 | 3.297 |
| 2, 3 ou 5 linhas, depois do `ANALYZE` | 3.297 | 3.297 |
| 1, 2, 3 ou 5 linhas, depois do `VACUUM` | De 554.198 a 558.198 | 3.297 |

**O teste do primeiro conserto não via isso.** Ele começava com 5 linhas depois do `ANALYZE`, que é um dos casos bons. Agora ele tem três começos, e o pequeno tem 1 linha. Com o comando de antes, ele lê 2.109.497 linhas em 2.000 eventos, e falha.

**Uma tabela vazia não estraga a gravação,** já que o plano que fica é feito depois de algumas execuções, quando já há linhas.

**Um teste que falhava às vezes** tem a mesma causa. O `test_the_rule_of_the_ids_uses_the_index` pede um plano com a tabela vazia, e a limpeza automática do PostgreSQL podia passar por ela antes. Depois de um `VACUUM` feito de propósito, ele sempre falha com o comando de antes. Agora ele roda nos três começos, e passa em todos.

**Estragado de propósito:** a sessão sem o `enable_seqscan` desligado, o `JOIN` da primeira versão, e duas mudanças pequenas no texto do comando. Os testes viram cada um.

**O resultado não mudou:** os 150 históricos aleatórios dos IDs, as tabelas dos exemplos compartilhados, e o `compare_consumers.py` com Python e Go, que deu igual.

## A conferência das esperas falhou de novo

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. O `test_the_right_client_passes` falhou mais duas vezes no CI, em mudanças que não mexem nele. É o erro da [primeira vez](#um-teste-que-falhou-uma-vez-na-main): a linha do cliente é lida com atraso, então a espera dele parece mais curta.

| Onde | A espera | O que a conferência viu | De quanto foi o atraso, se a causa for esta |
|---|---|---|---|
| `main`, depois do pull request 71 | 100 ms | 41 ms | 59 ms |
| `main`, depois do pull request 90 | 100 ms | 0 ms | 100 ms |
| Pull request 91 | 200 ms | 96 ms | 104 ms |
| Pull request 91 | 1.500 ms | 1.399 ms | 101 ms |

**Um limite maior não era a resposta.** O primeiro conserto aceitava 90 ms a menos que a espera, e o atraso não tinha motivo para ficar abaixo disso. O limite também não podia crescer: com 100 ms, um cliente que não espera nada passaria. A sessão de planejamento repetiu o erro lendo as linhas com 120 ms de atraso, e esta também.

**O tempo mínimo agora conta de algo que vem sempre antes da espera,** e não da linha. Assim, uma linha atrasada só deixa o tempo mais longo:

- **Antes de uma nova conexão,** conta da última coisa que o broker falso fez na que foi perdida.
- **Quando a função pede para tentar de novo,** conta do Fetch que trouxe os records. Pode haver muitas esperas antes do próximo Fetch, então elas se somam.

O tempo máximo continua contado da linha. O limite de 50 ou 90 ms saiu. O que sobra é 1 ms para cada espera: o relógio do cliente em Rattle só tem milissegundos inteiros, então uma espera certa de 100 ms pode levar 99,1.

**Com as linhas lidas 120 ms depois, de propósito,** em um teste, o cliente certo passa, e com a conta de antes ele falhava. Foram recusados um cliente que não espera e um que espera só a metade.

**Mais um caso tinha a mesma causa,** e foi a sessão de planejamento que o achou: `SIGTERM in the wait of a new try`. Ele mandava o sinal ao ler o primeiro `retry`, cuja espera tem só 100 ms. Com a linha atrasada, a espera já tinha acabado, e o cliente certo foi recusado em 10 de 10 rodadas. Agora o sinal vai na quinta espera, de 1,6 segundo, e o caso está no teste das linhas atrasadas.

**Todos os 26 casos que rodam no CI** foram então testados à mão com todas as linhas atrasadas, 3 vezes cada um. Com 120 ms, o cliente certo passou em todos. Com 200 ms, passou em 25: `SIGTERM in the function, which saved all` foi recusado uma vez em 3, e 16 vezes em mais 20 rodadas. Com 150 ms, ele passou em todas as 20. Com 400 ms, passou em 23. Os outros três mandam o sinal em um momento que aí já acabou: `nobody listens`, `SIGTERM in the function, which saved all` e `SIGTERM in the wait of the function, with records in memory`. Eles ficam como estão, já que o maior atraso no CI foi de 104 ms.

**Com a máquina ocupada,** com 8 programas que nunca param em 4 núcleos: o cliente certo passou em todas as 75 rodadas, o que não espera foi recusado em todas as 50, e o que espera metade do que a função pediu, em todas as 12.

**De onde vem o atraso, aqui.** Sem forçar nada, a leitura atrasou até 91 ms com a máquina livre, e até 109 com ela ocupada. Enquanto o Python cria um processo, nada mais roda nele, nem quem lê as linhas, e este teste cria uns 80 em poucos segundos. A maioria dos maiores atrasos aconteceu durante um desses momentos, e com a máquina ocupada os três mais longos levaram 100 ms cada. Outra ideia, a vez de cada thread, foi testada e não mudou o atraso.

**O que não se sabe:** ninguém viu o atraso no próprio CI, então esta é só a causa provável lá. Também não se sabe por que ele fica tão perto de 100 ms.

**Ainda não testado:** o cliente em Rattle com a conta nova. Só a máquina com o compilador pode fazer isso.

## O consumer em Go usa o SQL do consumer em Rattle

26/12/2026, em um contêiner na nuvem com 4 núcleos. O mantenedor decidiu que os três consumers usam o mesmo texto para a regra dos IDs, pela [decisão 58](../adr/0058-one-command-for-the-rule-of-the-ids.pt-BR.md), para que a Fase 7 compare os programas. Para isso, o assistente leu esse texto no código em Rattle. Ele também viu os outros comandos do mesmo arquivo, e não usou nada deles.

**O texto em Go não tinha defeito.** A sessão de planejamento mediu os dois com 200.000 linhas e o mesmo cliente: a mediana de 1.000 eventos foi de 427 ms com o de Go e de 317 ms com o de Rattle.

**O `pgx` aceita o texto como está,** sem nenhum tipo a mais. Um teste lê o arquivo em Rattle e compara os dois. As tabelas compartilhadas, os 150 históricos sorteados e o `compare_consumers.py`, com Python e Go, saíram iguais a antes.

**As linhas lidas** agora são contadas a partir de quatro começos: uma tabela nova, uma vazia depois do `VACUUM` e pequenas depois do `ANALYZE`, com 1 e com 6 linhas. O teste confere quantas linhas o PostgreSQL acha que existem, e desliga a limpeza automática nessa tabela. Nos quatro, 2.000 eventos leem 9.000 linhas pela chave, e nenhuma de outro jeito.

**Cada tabela pequena vê um defeito que a outra não vê.** A primeira versão só tinha a de 6 linhas. A sessão de planejamento viu que o texto que o consumer em Python tinha passa a partir dela, e só é visto a partir de 1 linha. Com 1 no lugar de 6, a condição `IS NOT NULL`, que o texto em Go já teve, deixou de ser vista. Por isso ficam as duas.

**Um sinal tem 10 segundos,** o limite do `docker stop`, nos testes do programa inteiro. Eles esperavam até 90 s, então um programa lento para sair passaria.

**Quebrado de propósito,** de cinco maneiras, e os testes viram todas:

| O que foi mudado | O que viu |
|---|---|
| `AND superseded_by IS NOT NULL` na regra | A comparação com o Rattle, e 1.005.000 linhas pelos ponteiros, só a partir de 6 linhas |
| O texto que o consumer em Python tinha | A comparação com o Rattle, e 2.754.177 linhas pela chave, só a partir de 1 linha |
| `enable_seqscan` ligado | Mais de 8.000.000 de linhas sem índice, em três dos quatro começos |
| A versão mais antiga vence | A comparação com o Rattle, os históricos e as tabelas compartilhadas |
| 15 s para sair depois de um sinal | O teste do sinal |

**Tempo:** cerca de 20 minutos.

## Dois casos depois de "não se sabe", no consumer em Go

26/12/2026, em um contêiner na nuvem com 4 núcleos. A [decisão 42](../adr/0042-after-not-known-read-the-offset.pt-BR.md) não falava de um caso. Nada tinha sido salvo, um `COMMIT` terminou com "não se sabe", e o banco tem então exatamente o primeiro offset da parte. Os consumers em Go e em Rattle seguiam dali, e o consumer em Python parava. O mantenedor decidiu que os três seguem. O texto da decisão muda com o consumer em Python, em outro pull request.

**O código em Go não muda:** ele já fazia isso, mas nenhum teste mostrava. O novo usa um PostgreSQL real. Ele perde o primeiro `COMMIT` de um programa, e outro programa salva records nesse meio-tempo. A parte tem os offsets 2 e 3:

| O offset que ele encontra então | O que o teste exige |
|---|---|
| 1, antes da parte | Ele para |
| 2, o primeiro da parte | A parte inteira é salva, e contada uma vez só |
| 5, depois do fim | Ele para |

**Quebrado de propósito,** de três formas, com todos os testes do pacote:

| O que foi mudado | O que viu |
|---|---|
| O primeiro offset também para (`<=` no lugar de `<`) | Só o teste novo |
| Um offset antes da parte não para | O teste novo e outros dois |
| Um offset depois do fim não para | O teste novo: o programa entra em pânico |

**O segundo caso** é o mesmo offset com outro `last_record_time_ms`, quando já havia algo salvo. O código só olha o offset, e tenta de novo. O mantenedor decidiu que isso fica assim, e que o consumer em Python faz igual. Um teste novo muda esse horário no banco depois do `COMMIT` perdido: a parte é salva, e contada uma vez só. Uma cópia do código que também comparava o horário parou ali, e só este teste do pacote viu.

## O offset depois do "não se sabe", igual nos três consumers

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. Um ponto da revisão geral, feito antes. O de Python não fazia o mesmo que os outros dois em dois casos da [decisão 42](../adr/0042-after-not-known-read-the-offset.pt-BR.md).

**O primeiro offset:** nada nunca foi salvo, a primeira parte termina em "não se sabe" e, quando o consumer lê de novo, o banco tem exatamente o offset do primeiro record dessa parte. O de Python parava. Os de Go e de Rattle seguem dali. A frase do de Python se contradizia: `the offset is 5, and not from 5 to 8`.

**O mantenedor decidiu que os três seguem.** Nada da parte está salvo nesse momento, então nada se perde nem se repete. A decisão agora diz isso, e nada mais mudou nela: um offset antes do primeiro record, ou depois do fim da parte, continua parando o consumer.

**O mesmo offset, com outro último record.** Algo já estava salvo, uma tentativa falha, e o banco tem o mesmo offset, mas não o mesmo último record. O de Python também parava aqui, com uma frase do mesmo tipo: `the offset is 10, and not from 10 to 20`. Ele comparava a linha inteira, e a decisão 42 decide só pelo offset. Agora ele faz o mesmo, e segue.

**O que isso custa:** o de Python não nota mais essa mudança enquanto roda. A [decisão 41](../adr/0041-the-consumer-recognizes-the-log.pt-BR.md) já diz que o último record só é comparado quando o programa inicia.

**Com um PostgreSQL real,** um teste novo faz a primeira tentativa falhar e depois põe o offset lá. A parte inteira é salva, uma vez só. Com o código de antes, ele para. Outro teste tem uma recusa de outro log no mesmo lugar: o consumer tenta mais uma vez e para, e não fica tentando sem fim. Um terceiro muda o último record: a parte é salva, uma vez só, e o último record passa a ser o dela.

**Estragado de propósito:** 8 mudanças, como as duas regras de antes, aceitar o offset antes do primeiro, ou um depois do fim da parte. Os testes viram todas.

**Não está aqui:** os de Go e de Rattle ganham um teste do primeiro caso nas sessões deles.

## O consumer em Rattle conversa com o PostgreSQL

26/12/2026, no mini PC, com o compilador. A terceira parte do programa: ele lê onde a última parte terminou, e tenta uma vez salvar uma parte. A [decisão 59](../adr/0059-the-eight-seconds-are-of-the-whole-try.pt-BR.md) tem as regras e o que está provado. Os dois clientes não mudaram.

**O contrato diz quais chamadas são feitas, e em que ordem.** Uma parte só é dada como salva depois de uma resposta do PostgreSQL, ao `COMMIT` ou à pergunta do offset. Sem conexão, nada é salvo antes dessa pergunta.

**Um script novo, `check_try.py`,** tem 70 casos em 26 segundos, em oito PostgreSQL reais, quatro de cada vez. Entre o programa e o PostgreSQL fica um proxy, um programa nosso que repassa os bytes. Ele perde ou corta um `COMMIT`, segura a resposta dele, corta a conexão depois de um número de bytes, ou atrasa tudo. Dentro do PostgreSQL, travas o fazem esperar na pergunta, em um comando ou no `COMMIT`.

| O que foi feito | O que se viu |
|---|---|
| A conexão cortada em 77 pontos, cada um depois de um `COMMIT` sem resposta | Todas as partes salvas, uma vez |
| Um `COMMIT` que espera mais de 8 segundos, e uma tentativa seguinte com um registro a mais | O primeiro `COMMIT` termina no meio da parte nova, que continua dali |
| O login, a pergunta e um comando, todos lentos | 8 segundos no total, e não para cada um |
| SIGTERM no login e na pergunta | Sai em menos de 1 segundo |
| SIGTERM em uma transação | A transação termina, e fica salva |
| SIGTERM logo depois de um `COMMIT` sem resposta | Sai em menos de 9 segundos |

**Um offset que já é o do primeiro registro,** sem nenhum offset antes da parte, quer dizer que 0 registros estão salvos. Isso está provado, e foi testado aqui: nada conta como salvo, e a parte inteira segue daquele offset.

Quebras de propósito: 32 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou.

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram | Ninguém viu |
|---|---|---|---|---|
| No programa, onde há prova | 19 | 19 | 0 | 0 |
| No que a especificação deixa de fora | 4 | 0 | 4 | 0 |
| Também na especificação | 9 | 4 | 5 | 0 |

- **A especificação deixa de fora** a ordem das colunas, o `WHERE` da pergunta, o nome do usuário e a lista de comandos que a conexão prepara.
- **A prova recusou,** também com a especificação mudada: uma parte dada como salva depois de um `COMMIT` sem resposta, ou com 0 dos registros salvos, uma decisão com o offset que o programa lembra e não com o que ele leu, e uma linha com dois offsets que não são seguidos.
- **Só os testes viram,** com a especificação mudada: 8 segundos para cada passo, um limite de 9,5 segundos, um limite de tempo que para o consumer, 0 linhas que o param, e uma recusa de outro log que é esquecida.

**Uma das 4 passou em todos os testes no começo:** uma pergunta que lê o offset de qualquer tópico. A tabela dos testes só tinha linhas de um. Agora ela também tem uma linha de outro tópico, e uma de outra partição.

**O cliente provado passa na nova conferência das esperas.** Depois [daquela mudança](#a-conferência-das-esperas-falhou-de-novo), o `check_run.py` rodou uma vez aqui com o cliente em Rattle, sem mais nada rodando: 45 de 45 casos, em 67 segundos. Nenhuma espera foi recusada, com uma folga de 1 ms para cada uma.

## O banco recusa dois offsets que não se seguem

26/12/2026, em um contêiner na nuvem com 4 núcleos e 15 GiB. A revisão geral achou que Python e Go podiam deixar registros de fora em silêncio, se uma linha de `consumer_offsets` tivesse um buraco entre os seus dois offsets. O de Rattle para. A [decisão 60](../adr/0060-the-two-offsets-follow-each-other.pt-BR.md) tem o caso, e a tabela agora recusa uma linha assim, com a migration 0005.

**Uma linha errada que já está lá** faz a migration falhar. Um teste volta à migration 0004, escreve a linha e roda: ela falha, e a linha e a versão ficam como estavam.

**Muitos testes criavam essa linha sem precisar.** Eles mudavam só o `next_offset`, para olhar outro defeito. Agora mudam os dois offsets, e cada um foi testado contra o erro para o qual existe:

| O teste | O que foi estragado | Visto |
|---|---|---|
| Python, outra pessoa move o offset | Qualquer offset é aceito depois de uma falha | Sim |
| Python, uma recusa de outro log | A recusa é esquecida | Sim |
| Python, outro último registro | Fica o de antes | Sim |
| Go, a frase depois de um offset dentro da parte | A frase tem o offset de dentro | Sim |
| Go, outra pessoa move o offset | Um offset antes da parte é aceito | Sim |

O `scripts/check_try.py` precisa da linha, para ver que o programa em Rattle para. Ele tira a regra só no banco daquele grupo.

**Estragado de propósito:** sem a migration, 11 testes falham. Outras três regras, `>`, `>=` e uma que não olha as linhas que já existem, também foram vistas. A primeira tentativa da quebra sem a migration não valeu: quem falhou foi o preparo dos testes, e não um teste.

**Os testes inteiros do programa em Python** rodaram com a regra, o que a revisão não tinha terminado: 93 de 93. O `compare_consumers.py` com Python e Go deu igual.

**Ainda não testado:** o `check_try.py` com o programa provado. Só a máquina com o compilador pode fazer isso.

## O producer confere a sua configuração

O producer aceitava qualquer tópico e qualquer porta. Um valor errado só aparecia depois, como erro da biblioteca do Kafka, com os feeds já lidos. A porta 70000 até virava a porta 4464, sem aviso. Agora o `produce` e o `show-messages` conferem os dois primeiro, com as regras, a ordem e as frases do consumer.

- **Um lugar só:** o `tremor_producer/settings.py` tem as regras, e o consumer em Python também as usa.
- **O tópico era lido quando o módulo era importado.** Agora o programa lê o tópico quando começa, e o entrega a quem publica.
- **O código de saída:** 0 sem `--once`, como nos consumers, para o Docker não iniciar o programa de novo. Com `--once`, e no `show-messages`, 1.
- **A senha e a porta do PostgreSQL** não são do producer. Um caso do `testdata/settings-v1.json` em que só uma delas está errada é bom para ele.

Os testes passam 65 dos 66 casos desse arquivo pelo producer. No outro tudo está errado, e a frase é a da senha. Os testes veem que, com um valor errado, nenhum feed é lido e nenhum cliente do Kafka é criado. Os comandos reais também foram executados com valores errados: uma linha, sem a pilha de chamadas e sem o valor.

**Quebrado de propósito:** 24 vezes, nas regras, na ordem delas, na frase, nos códigos de saída e no que vem primeiro. Os testes viram todas.

**A revisão achou uma que eles não viam.** Com `earthquakes` fixo em quem publica, ou no que o `show-messages` lê, os testes passavam: eles só viam o nome entregue. Agora um teste usa um Kafka real com um tópico de outro nome. As mensagens do `produce --once` vão para ele, o `show-messages` lê dele, e o `earthquakes` continua vazio. Com cada um dos dois quebrado, ele falha.

## O servidor da verificação do site continua vivo depois de um erro

Em uma máquina em que o navegador não abria, o `test_a_full_pipe_waits_for_nobody`, que não tem nada a ver com o site, falhou na mesma execução que os cinco testes do navegador. Sozinho, ele passava.

**A causa:** o `serve`, no `scripts/check_site.py`, só parava o seu servidor se nada quebrasse. Depois de um erro, a thread dele continuava a vigiar o número de um socket já fechado. O Linux dá esse número ao próximo arquivo aberto. Quando era o pipe do outro teste, a thread o mantinha aberto, e uma escrita sem leitor dava certo.

Depende do número, e por isso só acontece às vezes. Com o número forçado, a escrita deu certo 3 vezes em 3, e nenhuma com o servidor parado. Agora ele para em todos os casos, com um `finally`, e um teste vê que nenhuma thread fica. **Quebrado de propósito:** sem o `finally`, esse teste falha.

## O programa do consumer em Rattle

26/12/2026, no mini PC, com o compilador. A quarta parte junta as peças: as configurações, a primeira leitura, as partes de cada entrega, o log e os sinais. A [decisão 61](../adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md) tem as regras e o que está provado. O que já estava aprovado não mudou.

**A prova liga as pontas** que a [decisão 57](../adr/0057-the-database-and-the-client-have-two-offsets.pt-BR.md) deixou abertas. O offset que decide é o que foi lido, e o cliente do Kafka ouve o que `saved_up_to` dá, e nada mais.

**Um teste achou um erro que a prova tinha aceitado.** Entre duas partes, o programa procurava um sinal com uma espera que já tinha acabado, e essa espera voltava antes de perguntar ao Linux. Por isso, um SIGTERM só era visto depois da entrega inteira, ou na espera seguinte. O contrato não dizia nada disso. Agora o programa pergunta direto ao Linux, e o contrato diz que não há outra parte sem essa pergunta.

**A revisão achou um buraco do mesmo tipo.** O cliente chama `save` uma vez para cada entrega, e o contrato de `save` não diz nada da nossa conexão e do nosso offset. Por isso, a prova seguia o offset no meio de uma entrega, mas não de uma entrega para a seguinte. Três programas quebrados ali passaram pela prova e por todos os testes: um que esquece o offset entre duas entregas, um que o esquece quando escreve o log, e um que começa com o errado. Agora o trabalho está em funções nossas, com contratos que têm os dois, e a prova recusa os três. O contrato novo também diz que registro conta como já salvo, o que antes só os testes viam.

**Um script novo, `check_consumer.py`,** inicia o programa com um Kafka e sete servidores PostgreSQL só dele: 44 casos, em cerca de 40 segundos.

| O que foi feito | O que se viu |
|---|---|
| Uma entrega só com o registro já conhecido | Nada é escrito, e o próximo registro é salvo |
| O registro conhecido, com um novo | Só o novo é salvo |
| Outro registro no lugar do último | Ele para, e nada é escrito |
| Uma versão desconhecida logo no primeiro registro | Ele para, e nada é escrito |
| SIGTERM durante a leitura do offset, e logo antes dela | Sai em menos de 10 segundos, e não diz que vai tentar de novo |
| SIGTERM na primeira parte de 1.500 registros | Essa parte termina com 1.000 registros, e o resto fica para o próximo programa |
| A conexão perdida, no começo e em cada `COMMIT` | Cada espera do log é o tempo até a próxima conexão, com uma margem de 0,5 s |

**Do SIGTERM até sair,** em 10 rodadas dos casos, 90 saídas ao todo, com cinco grupos em paralelo e sem mais nada rodando:

| Quando o SIGTERM veio | Saídas | A mais longa |
|---|---|---|
| Logo depois de um `COMMIT` sem resposta, antes da leitura do offset | 10 | 8,006 s |
| Em uma parte que espera uma trava, que o teste solta depois de 0,3 s | 10 | 0,614 s |
| Durante a leitura do offset | 10 | 0,001 s |
| Em qualquer outra espera, também sem Kafka | 60 | 0,001 s |

A primeira é o limite de 8 segundos da tentativa, e o `docker stop` espera 10.

**Os três consumers deixam o mesmo,** no `compare_consumers.py`, com os exemplos e terremotos reais, e com uma versão desconhecida.

**Para a regra da [decisão 60](../adr/0060-the-two-offsets-follow-each-other.pt-BR.md)** faltava uma verificação, que só esta máquina pode fazer: o `check_try.py` com o programa provado. Ele rodou com a migration 0005: 70 de 70 casos, em 26 segundos.

Quebras de propósito: 38 mudanças, cada uma em uma cópia, e uma cópia sem mudança, que passou. Depois da mudança do contrato, todas rodaram de novo.

| Onde estava o erro | Quantas | A prova recusou | Só os testes viram | Ninguém viu |
|---|---|---|---|---|
| No caminho do offset, no registro conhecido e na pergunta sobre os sinais | 24 | 24 | 0 | 0 |
| No que a especificação deixa de fora | 11 | 0 | 11 | 0 |
| Nas três linhas que os contratos não alcançam | 3 | 0 | 3 | 0 |

- **A prova recusou,** por exemplo: o offset de antes mantido depois de uma parte salva, a entrega inteira dada por salva, "não se sabe" tratado como salvo, e uma pergunta sobre os sinais que pede outra coisa.
- **A especificação deixa de fora** as linhas do log, as esperas do começo e o fim do programa. Uma especificação disso repetiria o código.
- **Uma das 24 passou em todos os testes no começo,** e também na prova, antes do contrato novo: a primeira entrega inteira tratada como conhecida, o que perde os registros novos. O caso do registro conhecido com um novo existe por causa dela.
- **Três linhas ficam fora do alcance dos contratos:** onde `save` e `report` chamam as nossas funções, e onde o programa passa adiante o que leu no começo. A princípio, ninguém via um programa que esquece o offset ali. Ele não perde nada: o comando do offset muda 0 linhas, a transação é desfeita, e o programa abre outra conexão, lê o offset e salva a parte, com o mesmo log. Por isso, um teste novo conta as conexões: sem falha, há só uma, para tudo. Ele vê o erro em cada uma das três linhas.
- **Duas das 11** só são vistas pelos testes do pacote: a conta de uma parte salva só até o meio. Esse caso com servidores reais fica para a próxima parte.
- **Outras duas não contam.** Elas também mudavam a especificação, e a prova parou só porque os passos dela não se encaixavam. A que tira a pergunta sobre os sinais é o erro contado acima, que a prova tinha mesmo aceitado.

**O `test_check_kafka.py` falhou uma vez,** quando o `check_consumer.py` rodava ao lado. No fim, ele pedia ao Docker qualquer contêiner com `tremor-check-kafka` no nome, para ver que nada ficou para trás, e achou o Kafka da outra verificação. As duas usam a mesma função para dar o nome. Agora ele só procura o número do próprio processo, que está no nome. No CI, o teste novo faria com que ele falhasse do mesmo jeito.

**No CI,** que não tem o compilador, o consumer em Python fica no lugar do de Rattle em três dos sete grupos. Um programa errado passa por todos, e cada um o vê.

## Falhas e velocidade, com o programa em Rattle

2026-12-27, no mini PC. Esta é a última parte do programa. Nenhum código em `rattle/` mudou, e nenhuma especificação.

**Um script novo, `check_outages.py`,** mata o programa de verdade, um Kafka real e um PostgreSQL real. São seis grupos, cada um com os seus servidores, e todos rodam em paralelo: 107 casos, em cerca de um minuto. Em cada grupo, todas as colunas de todas as tabelas são comparadas com um modelo, também os registros recusados e o offset.

| Grupo | O que acontece | O que se viu |
|---|---|---|
| O programa morre | `SIGKILL`, 20 vezes, em uma carga de 40.000 registros com um terço recusado | 10 mortes com linhas escritas e sem `COMMIT`, pelo que o PostgreSQL diz de cada transação, e 10 depois que o offset andou. 11 vieram depois de um registro sem hora, e o programa seguinte o reconheceu. Sobraram 25.000 registros depois da última morte |
| Um `COMMIT` que termina tarde | O programa morre enquanto o `COMMIT` dele espera, e chegam mais registros | O programa seguinte acha 600 dos seus 1.000 registros já salvos, e continua dali |
| O PostgreSQL cai | `docker stop` e `docker kill`, em uma transação com linhas escritas | O mesmo processo salva o resto, e o que chegou depois. 2 linhas de log em cada queda |
| O PostgreSQL congela | `docker pause`, por mais tempo que duas tentativas de 8 segundos | O mesmo, com 2 linhas |
| O Kafka cai | `docker stop` e `docker kill`, com mais para ler | O mesmo, com 3 linhas |
| O Kafka congela | `docker pause`, até o tempo do pedido acabar | O mesmo, com 1 linha |

**O SIGTERM durante uma queda** sempre terminou com o código 0. O mais lento foi com o PostgreSQL congelado no meio de uma transação: de 7,8 a 7,9 segundos em 5 saídas, uma em cada rodada, já que a transação tem os seus 8 segundos para terminar. O limite são os 10 segundos do `docker stop`. Nas outras 29 saídas, no máximo 0,3 segundo.

**O log de uma queda,** com `docker kill` no Kafka:

```text
2026-12-27T13:41:12.882Z INFO batch saved: 1000 records, next offset 25600, 256 ms
2026-12-27T13:41:13.135Z INFO batch saved: 1000 records, next offset 26600, 251 ms
2026-12-27T13:41:13.135Z WARNING Kafka: request 1 broke: the other side closed the connection
2026-12-27T13:41:13.235Z WARNING Kafka: it did not connect: error 111 of Linux
2026-12-27T13:41:13.436Z WARNING Kafka: request 18 broke: error 104 of Linux
2026-12-27T13:41:29.838Z INFO batch saved: 1000 records, next offset 27600, 369 ms
```

E com `docker stop` no PostgreSQL:

```text
2026-12-27T13:40:55.941Z INFO batch saved: 1000 records, next offset 1000, 331 ms
2026-12-27T13:40:56.193Z WARNING trying again in 1 s: PostgreSQL 57P01: it was told to stop
2026-12-27T13:40:57.194Z WARNING trying again in 2 s: PostgreSQL connection: error 111 of Linux
2026-12-27T13:40:59.615Z INFO batch saved: 1000 records, next offset 2000, 416 ms
```

O cliente espera no máximo uns 5 segundos entre duas tentativas, então pelo menos 11 dos 16 segundos da primeira são o Kafka iniciando de novo depois de uma morte súbita.

**O `COMMIT` atrasado** é o caso que a [decisão 42](../adr/0042-after-not-known-read-the-offset.pt-BR.md) só tinha pela leitura das regras. As linhas são as que a [página do consumer](../consumer.pt-BR.md) promete: uma para cada registro recusado da parte inteira, e um `batch saved` com 1.000, contando também os 600 que o primeiro programa tinha salvado.

**O `WHERE` do offset, tirado de propósito:** neste caso, as tabelas e o log não mostraram o erro, com registros recusados ou sem nenhum. O programa novo espera pelas linhas do antigo, grava os mesmos eventos, o que não muda nada, e diz o mesmo. O único sinal foi o número de conexões: com o `WHERE` há uma segunda, para ler o offset de novo. Por isso, o caso conta as conexões. O `WHERE` serve para outra coisa: alguém que move o offset. Sem o `WHERE`, o `check_try.py` viu 4 casos errados dos seus 70: o programa gravou o offset dele por cima do outro, e disse que a parte estava salva.

### Velocidade

O `measure_consumer.py` roda o programa sozinho, sem mais nada trabalhando. O tópico já está cheio, e cada rodada tem um PostgreSQL vazio só dela, com a configuração do projeto. O mini PC tem um Ryzen 5 7430U com 12 threads e 61 GiB de memória, e tudo fica na mesma máquina.

**A carga** repete as 1.854 mensagens de uma semana, cada vez com IDs novos. Uma semana tem 137 mensagens com outro ID, e nenhum deles é de outro evento da mesma semana. Então uma parte da carga é inventada:

| | Em 64 partes | Em 300 partes |
|---|---|---|
| Registros | 64.001 | 300.000 |
| Eventos da semana, com um ID novo | 55.782 | 261.000 |
| Deles, com outro ID real | 4.117 | 19.282 |
| Deles, com outro ID inventado | 25.938 | 121.351 |
| Eventos que trocam de ID, e enchem `superseded_by` (inventados) | 5.479 | 26.000 |
| Versões novas de eventos já salvos (inventadas) | 2.740 | 13.000 |

**Eventos por segundo,** do início do programa até o último `COMMIT`. A conta inclui a abertura das conexões e a primeira leitura, que levaram 0,05 segundo ou menos. **A carga não é real:** quase todos os outros IDs, e todas as trocas de ID e versões novas, são inventados, como diz a tabela acima:

| Rodada | Registros | Segundos | Por segundo |
|---|---|---|---|
| 1 | 64.001 | 24,76 | 2.585 |
| 2 | 64.001 | 24,80 | 2.581 |
| 3 | 64.001 | 24,94 | 2.566 |
| 4 | 300.000 | 132,53 | 2.264 |

**Corrigido depois: as rodadas 1 a 3 têm um erro da medição.** O tempo delas inclui 5 segundos em que o programa só esperou. Sem eles, são cerca de 3.200 por segundo. O Kafka responde quando há 1 MiB para ler, ou depois de 5 segundos ([decisão 19](../adr/0019-checkpoints-that-kafka-waits-for.pt-BR.md)), e os últimos 7.001 registros desta carga têm 1.027.449 bytes, um pouco menos. O programa faz o que deve, e a rodada 4 não tem essa espera. O erro foi achado quando [os três consumers foram medidos](#o-degrau-nos-três-consumers): 64 partes de uns 280 ms são 18 segundos, e a rodada levou 23. As horas do log mostraram então 5,006 segundos sem nada entre duas partes, sempre no mesmo lugar.

**O que ficou de fora:** o producer, uma rede entre máquinas, um limite de processador ou de memória para o programa, e os registros recusados. Python e Go foram medidos [depois](#o-degrau-nos-três-consumers).

**A rodada longa,** a cada 50 partes:

| Partes | Mediana de uma parte | Memória | Pico até ali |
|---|---|---|---|
| 1 a 50 | 279 ms | 24.748 KiB | 24.748 KiB |
| 51 a 100 | 481 ms | 27.756 KiB | 27.756 KiB |
| 101 a 150 | 487 ms | 27.856 KiB | 27.856 KiB |
| 151 a 200 | 484 ms | 27.860 KiB | 27.860 KiB |
| 201 a 250 | 488 ms | 27.912 KiB | 27.912 KiB |
| 251 a 300 | 489 ms | 27.920 KiB | 27.920 KiB |

**A memória ainda sobe, um pouco.** Depois da primeira parte, o pico subiu 15 vezes: de 19.616 a 27.756 KiB até a parte 87, e mais 164 KiB nas 200 partes depois da parte 100.

**Uma parte não fica mais lenta com a tabela, mas há um degrau.** O PostgreSQL leu 3,43 linhas por registro, com 64 partes e com 300. Mas em todas as rodadas, perto da parte 57, uma parte passou de uns 280 para uns 500 ms de uma vez, e ficou ali.

**A causa** está no PostgreSQL, e cinco rodadas de 64 partes, uma de cada vez, mostraram isso:

| O que mudou | O que aconteceu |
|---|---|
| Nada | O degrau veio menos de 2 segundos depois que o PostgreSQL analisou as tabelas sozinho |
| Sem análise automática | Nenhum degrau |
| O mesmo, e um `ANALYZE` na parte 15 | O degrau veio logo depois dele |
| Só planos gerais, `plan_cache_mode = force_generic_plan` | Nenhum degrau, também depois da análise automática |
| Só planos para cada chamada | Lento desde a primeira parte |

Depois da análise, o PostgreSQL acha que vale a pena um plano novo para cada chamada do comando dos IDs. Ele fez 24.090 planos em 24.355 chamadas, o que levou 3,6 segundos, mais que o 1,4 segundo da execução deles. Os outros dois comandos ficaram com o plano geral. Nenhuma linha a mais é lida, por isso a [decisão 48](../adr/0048-how-python-sees-time-and-errors.pt-BR.md) não vê isso.

**O `force_generic_plan` foi só uma experiência,** em uma rodada de 64 partes, que começou com as tabelas vazias, como todas as outras. Ele não foi medido com tabelas já cheias quando o programa inicia, nem em uma rodada mais longa. Tudo isso veio [depois](#o-degrau-nos-três-consumers), com os três consumers.

### Quebras de propósito

| Onde estava o erro | Quantas | A prova recusou | As verificações novas viram | Ninguém viu |
|---|---|---|---|---|
| Em cópias do programa em Rattle | 14 | 3 | 11 | 0 |
| No consumer em Python, por fora, para o que a prova em Rattle não deixa construir | 2 | | 2 | 0 |

- **A prova recusou** uma tentativa de 12 segundos, uma sessão que pode ler tabelas inteiras, e um programa que começa depois do último registro, e não nele.
- **Dois erros escaparam no começo,** e a verificação mudou. Um log com uma linha para cada tentativa do Kafka passava, porque até 8 linhas eram aceitas: agora, uma linha não pode se repetir em 30 segundos. E um registro sem hora, salvo com a hora 0, deixava a verificação esperando por um programa que já tinha parado.
- **Duas das 11 só são vistas pelo número de conexões:** o `WHERE` do offset, e o primeiro offset de todos, gravado por cima do que já está lá.

### Não conferido

- **As subidas pequenas da memória:** causa não conhecida.
- **Mais de 300 partes,** para a memória e para o tempo de uma parte.
- **Um log que repete linhas com o Kafka congelado:** há só uma tentativa antes da volta. O mesmo erro é visto quando o Kafka para ou morre.
- **O degrau do tempo em Python e em Go:** medido [depois](#o-degrau-nos-três-consumers).

**No CI,** que não tem o compilador, o consumer em Python passa pelas mortes do programa e pelas quedas do PostgreSQL. O `COMMIT` atrasado e os dois grupos do Kafka olham o que é só do consumer em Rattle, e o PostgreSQL congelado demora demais. Um programa errado passa pelos seis, e cada um o vê. O `measure_consumer.py` roda ali com 3 partes, para conferir as contas e não a velocidade.

**O job dos testes foi dividido.** Com os dois testes novos no job `test`, ele levou 8 min 54 s, com um limite de 10. Nas rodadas antes deste pull request, ele levou de 5 min 44 s a 7 min 42 s. Agora eles têm um job próprio, `outages`, em outra máquina:

| Job | Antes da divisão | Depois |
|---|---|---|
| `test` | 8 min 54 s | 7 min 19 s |
| `outages` | | 1 min 59 s |

É uma rodada de cada, e o tempo muda de uma rodada para outra. A parte mais lenta do `test` tem os mesmos 809 testes nas duas: levou 8 min 34 s com os testes novos ao lado, e 7 min 2 s sem eles. A causa provável é que eles disputam o processador. Os dois testes novos quase só esperam, então rodam em paralelo.

**Nenhum arquivo fica sem cobertura.** O job `test` deixa `check_outages.py` e `measure_consumer.py` fora da conta dele, e o `outages` pede 95% de cada um: eles têm 96,46% e 98,89%. Em um computador, `uv run pytest --cov` continua contando tudo junto.

## O degrau nos três consumers

**O degrau aparece nos três.** Por isso, o `tremor_consumer` agora usa sempre planos gerais, por uma linha em `create-users.sql` ([decisão 62](../adr/0062-general-plans-for-the-consumers.pt-BR.md)). É para a comparação da Fase 7, e não para o uso real. Nenhum programa, migration ou especificação mudou.

Foram 54 rodadas no mini PC, um programa de cada vez e sem mais nada rodando: três de cada caso, trocando a ordem dos programas. "Como antes" é sem a configuração, e "gerais" é com ela, colocada por fora. Os registros por segundo são a mediana de três rodadas:

| Carga | Planos | Rattle | Python | Go |
|---|---|---|---|---|
| 300.000 registros, tabelas vazias | Como antes | 2.279 | 2.304 | 2.393 |
| 300.000 registros, tabelas vazias | Gerais | 3.462 | 3.380 | 3.651 |
| 64.001 registros, com 300.000 já gravados | Como antes | 2.017 | 1.914 | 2.079 |
| 64.001 registros, com 300.000 já gravados | Gerais | 3.475 | 3.307 | 3.661 |
| 64.001 registros, tabelas vazias | Como antes | 2.582 | 3.354 | 3.670 |
| 64.001 registros, tabelas vazias | Gerais | 2.797 | 3.396 | 3.564 |

- **O que o degrau tira:** de 32% a 34% na carga longa, e 42% ou 43% com as tabelas cheias, em que uma parte já começa lenta.
- **Uma parte na carga longa, como antes:** de 275 para 484 ms em Rattle, de 248 para 463 em Python e de 269 para 463 em Go. São as medianas das 10 primeiras e das 10 últimas partes. Com planos gerais, todas ficam entre 246 e 292 ms.
- **As linhas lidas** foram 3,43 por registro nas 54 rodadas. As tabelas tinham as contas certas no fim, e os três programas deixaram o mesmo conteúdo.
- **A carga curta diz pouco.** Python e Go terminam antes de o degrau vir, e o programa em Rattle tem nela os 5 segundos de espera. A causa provável de não ver essa espera em Python e Go é que eles pedem os próximos registros enquanto salvam.

**As três bibliotecas preparam o comando dos IDs.** Uma rodada de cada caso, com um `ANALYZE` no meio, mostrou isso com o `pg_stat_statements`. Depois do `ANALYZE`, o PostgreSQL fez um plano novo em cerca de 98% das chamadas. Com planos gerais, fez 2 em cerca de 11.700 chamadas.

**Causa não conhecida:** em uma das três rodadas longas do Rattle com planos gerais, 10 partes levaram de 457 a 1.416 ms. Ela terminou em 91,6 segundos, e as outras duas em 85,5 e 86,6.

**As medições estão no repositório:** o [log de cada rodada](../../measurements/phase-5/plan-step/logs), o que foi impresso na [primeira](../../measurements/phase-5/plan-step/rounds-1.log) e na [segunda](../../measurements/phase-5/plan-step/rounds-2.log) série, os [números brutos](../../measurements/phase-5/plan-step/rounds.jsonl) e os [planos](../../measurements/phase-5/plan-step/prepared.log). Neles, `as it is` é o que este texto chama de "como antes". `long` é a carga de 300.000 registros, `full` a que começa com tabelas cheias, e `empty` a curta.

**Para repetir,** o `measure_consumer.py` aceita qualquer um dos três programas: o de Rattle, o `.venv/bin/consume`, ou o que o `go build ./cmd/consume` cria. Agora ele usa planos gerais. Para medir como antes, tire a linha do `create-users.sql` em uma cópia do projeto. **Três coisas ainda não podem ser repetidas só com o que está no repositório:** as rodadas com tabelas cheias, a troca da ordem e a contagem dos planos. Os scripts delas vêm com o ensaio da Fase 7.

**Não conferido:** uma carga só de terremotos reais, mais de 364.001 registros, os contêineres com 2 CPUs da Fase 7, e planos gerais para outros comandos.

## O ensaio usa o catálogo inteiro

27/12/2026, na sessão de planejamento, em um contêiner na nuvem. O mantenedor mudou a ideia do [ensaio da Fase 7](../plan.pt-BR.md#um-ensaio-da-fase-7) antes de existir qualquer código dele.

**O que estava errado no plano:** ele pedia "uma parte" do catálogo da USGS, e não dizia quanto. A sessão de planejamento propôs 300.000 eventos, e uma parte pequena com versões novas. O mantenedor recusou as duas coisas. Um ensaio com uma parte diz pouco sobre quanto o todo demora, e a Fase 7 não vai ler mudanças recentes. Então o ensaio usa tudo, até um fim que é o mesmo para os três, uma imagem de cada vez e sem mais nada rodando. Os tempos dele dizem depois se a Fase 7 precisa de um corte.

**O tamanho:** uns 4 a 5 milhões de eventos. É uma estimativa, a partir da contagem de alguns anos: 60.557 em 1990, 129.529 em 2008, 189.121 em 2019 e 140.723 em 2025. A pergunta sobre o catálogo inteiro falhou, com o erro 503, e ninguém insistiu. A uns 3.400 por segundo, cada consumer levaria de 20 a 25 minutos. Nada acima de 364.001 registros foi medido.

**Os eventos antigos são lidos.** Seis amostras do catálogo, com 5.512 eventos, passaram pelo leitor do producer e pelo validador em Python. Nenhum estava malformado, nem os de antes de 1970, que têm a hora negativa:

| Amostra | Eventos | Recusados |
|---|---|---|
| 1906 – 1911 | 512 | 144 |
| 1965 | 1.000 | 31 |
| 1985 | 1.000 | 207 |
| 2003 | 1.000 | 20 |
| 2019 | 1.000 | 1 |
| 2025 | 1.000 | 0 |

- **Os motivos:** 264 sem magnitude, 138 sem profundidade, e 1 com a magnitude fora do intervalo. Os antigos são mais recusados, então o ensaio também vai usar a tabela dos recusados muito mais do que o feed usa.
- **Nenhum ID veio duas vezes,** e cerca de 1 evento em cada 10 tem outro ID.
- **Não conferido:** o catálogo inteiro, e estas amostras em Go e em Rattle.

**Os limites ficam:** 2 CPUs e no máximo 16 GiB de memória para cada imagem, como diz o plano. O que o mantenedor pede é que nenhum consumer concorra com outro: há um producer e uma partição, e os três nunca rodam ao mesmo tempo.

## Por que o consumer em Rattle para

27/12/2026, no mini PC. As frases com que o programa para estavam em `docs/consumer.md`, mas nenhum teste do programa de verdade tinha visto algumas delas. Um script novo, `check_stops.py`, agora vê: 65 casos, em cerca de 80 segundos. São oito grupos ao mesmo tempo, cada um com um Kafka e um PostgreSQL só dele. Nenhum defeito foi achado no programa.

**O que passou a ser testado, com servidores reais:**

| O quê | O que foi visto |
|---|---|
| Offset fora do log | Ele para com a frase certa se o começo do log foi apagado, e se o log é mais curto do que o que foi salvo |
| Mais curto por exatamente um record | Para o Kafka isso não é erro, então ele espera. Ele para quando chega outro record |
| Outro log com o mesmo nome, e nenhum offset salvo | Ele para nos records recusados que já estão lá |
| Tópico que não existe | Ele para depois de um minuto, e não cria o tópico |
| Dois programas juntos | Um fica parado com um record na mão, e o outro salva esse record. Quando o primeiro acorda, ele para e não escreve nada, e o outro segue trabalhando |
| Linha do offset apagada | Ele para, e a frase diz `missing` |
| Sem permissão, e tabela que falta | `42501` e `42P01`: ele para e não salva nada. Quando tudo volta ao normal, o próximo salva tudo |
| Senha errada | Uma entrada no log do PostgreSQL, também 3 segundos depois ([ADR 44](../adr/0044-when-docker-starts-it-again.pt-BR.md)) |
| Transação cancelada | Os records dela são salvos ([ADR 27](../adr/0027-records-of-aborted-transactions-come-too.pt-BR.md)) |
| Log que ninguém lê | 10.000 records, duas vezes com o pipe cheio. As linhas que saíram e as que ele diz que se perderam dão 6.679, o total certo, e nenhum record se perde |
| PostgreSQL ausente no começo | Ele espera 1, 2, 4, 8, 16, 30 e 30 segundos: é o que diz o log e o que mostra o relógio |
| Kafka ausente por muito tempo | O mesmo aviso sai de novo depois de 30 segundos, e não antes |
| SIGINT | Ele sai como com o SIGTERM |

**O log não tem segredo.** Cada programa que estes scripts iniciam é olhado quando termina, não só os deste script. Se o log dele tem uma senha, ou uma palavra marcada que está nas mensagens, o script falha. No teste do log cheio, essa palavra está em mensagens recusadas: na chave de algumas, e dentro de outras que acabam cedo demais.

**Um erro da verificação, não do programa.** Na primeira rodada, o log da senha errada veio vazio. A verificação lia o log assim que o programa terminava, antes de a última linha chegar. Agora ela espera o fim do log.

**Vistos falhando:** 19 consumers errados, cada um com um erro, passaram pelo grupo que tem que ver esse erro, e todos foram vistos. Mais um nem compilou: ele começava no offset seguinte, sem olhar o último record, e a prova o recusou. Nem todo caso foi quebrado de propósito. Dois que não foram: que ninguém cria o tópico, e que nada é salvo sem permissão.

**No CI,** o consumer em Python passa por três grupos: o tópico que não existe, o log cheio e a transação cancelada. Os outros olham frases que são só do consumer em Rattle, ou medem esperas. Um programa errado passa pelos oito. Esses testes ficam no job `outages`.

**Não testado com o programa:** uma cota e um lote comprimido. Só o leitor, que é uma parte dele, foi testado com os dois, pelo `check_kafka.py`.

**Ainda sem teste:**

- O Docker iniciar o programa de novo: ainda não há imagem.
- O catálogo inteiro com 2 CPUs: isso é o ensaio.
- O Kafka mandar um record de antes do offset, ou uma lista sem brokers. Um Kafka real nunca fez isso aqui. A lista vazia foi testada com um falso.
- Uma falha do relógio, ou do registro dos sinais: não foi achado um jeito simples de provocar.
- Uma queda de energia, ou dias de trabalho sem parar.
- Um log trocado enquanto o programa roda só aparece no próximo começo, como a [ADR 41](../adr/0041-the-consumer-recognizes-the-log.pt-BR.md) aceita.

**Só provado, e nunca visto com um servidor real:**

- Nenhuma soma de offsets ou de tempos passa do limite, também com os maiores valores.
- O código nunca entra em pânico, não importa o que chegue. Os testes só mostram as entradas que tentaram.
- Se o relógio falha no meio de uma tentativa, ela termina sem dizer que salvou.

## Um arquivo do Rattle com os comentários do Python

27/12/2026, no mini PC. O mantenedor quer os comentários do Rattle no formato dos do Python: `Args:`, `Returns:` e `Raises:`, em blocos. O que não tem nome assim no Python ganha um bloco próprio, como `System calls:`. Por enquanto só mudou o `rattle/tremor_kafka/client/src/connection.rt`, como exemplo. O [plano](../plan.pt-BR.md) deixa os outros arquivos para a revisão geral.

- **O formatador mantém os blocos.** O `rattle_format` terminou sem erro e não mudou nada no arquivo. Ele corrigiu uma cópia com uma linha fora do lugar, então ele olha mesmo o arquivo.
- **Uma frase dizia mais do que está provado,** também antes da mudança: que depois de qualquer erro de `connect` o socket é fechado. Se o Linux não dá um socket, não há o que fechar, e a especificação diz isso. Agora o comentário também diz.
- **Só mudaram comentários.** O código, os contratos e as provas são os mesmos.

## O consumer em Python avisa que o tópico não existe

27/12/2026. A última comparação dos três consumers achou uma diferença. Com um tópico que não existe, o `docs/consumer.md` pede a linha `WARNING Kafka: WHY` uma vez por queda, e de novo a cada 30 segundos. O consumer em Python esperava os seus 60 segundos sem nenhuma linha, e só então dizia por que parou.

- **A causa:** o `judge`, no `reader.py`, só marcava a hora nos erros de tópico ausente, e não os avisava.
- **O teste não viu,** e o motivo é este: o grupo `no_topic` do `check_stops.py` jogava fora toda linha que começa com `WARNING Kafka: `, porque ali cada consumer tem as suas palavras. Assim, nenhuma linha valia tanto quanto as certas.
- **O que mudou no programa:** esses erros saem pela regra dos outros. Os 60 segundos e a frase final são os mesmos.
- **O que mudou na verificação:** ela exige uma linha no começo, outra depois de 30 segundos, e nenhuma antes disso. As palavras são livres. Uma terceira pode vir na hora da parada, depois de 60 segundos: é o que acontece em Python e em Go.

**Mais uma coisa que a verificação nova viu.** Perguntar ao Kafka e ler dele dão dois códigos diferentes para o mesmo tópico ausente. Com um aviso para cada código, saíam duas linhas quase juntas. Agora esses códigos contam como um só tipo de erro.

**Visto falhar:** o grupo `no_topic` com o código antigo, 4 de 6 casos certos, e com o novo, 6 de 6. Outras quatro cópias erradas também foram vistas: um aviso para cada código, um a cada pergunta, um só, e um a cada 20 segundos. O programa em Go passa sem nenhuma mudança.

**Não conferido:** o programa em Rattle com a verificação nova. Só a máquina que tem o compilador pode fazer isso.

## A comparação final dos três consumers

27/12/2026, no mini PC. Rattle, Python e Go leram os mesmos tópicos, um de cada vez e nunca juntos. Isto confere que eles deixam o mesmo resultado, e não diz nada da velocidade. Foram duas rodadas, porque a primeira achou uma diferença.

| | Primeira rodada | Segunda rodada |
|---|---|---|
| A `main`, no commit | `2973683` | `35bfe91` |
| `compare_consumers.py`, em três ordens | 30 comparações, todas iguais | 30 comparações, todas iguais |
| `no_topic`, `full_log` e `cancelled`, com o Python | 19 de 19 | 21 de 21 |
| Os mesmos, com o Go | 19 de 19 | 21 de 21 |
| Os mesmos, com o Rattle | não rodou | 21 de 21 |

- **As três ordens:** cada consumer foi o primeiro uma vez. Os programas em Go e em Rattle foram compilados a partir do commit da rodada.
- **O que é comparado:** todas as colunas de todas as tabelas, menos os horários da gravação, as linhas dos records recusados, a contagem dos records, a última linha e o código de saída. São dois tópicos: os exemplos com uma semana de terremotos reais, e um com uma mensagem de versão desconhecida.
- **A diferença da primeira rodada:** o consumer em Python não avisava enquanto o tópico faltava. A verificação não viu isso, porque descartava essas linhas: foi visto na leitura dos logs. A [correção](#o-consumer-em-python-avisa-que-o-tópico-não-existe) veio antes da segunda rodada, e a verificação tem dois casos a mais desde então.
- **Na segunda rodada,** os três avisaram logo e de novo depois de 30 segundos. O Python e o Go também avisaram ao parar, o que é permitido. Assim, o programa em Rattle, que aquela correção tinha deixado por conferir, também passa.
- **As linhas perdidas:** com o log cheio, a soma foi 6.679 nos três.

**Qual teste cobre cada caso.** Os casos são os de [por que o consumer em Rattle para](#por-que-o-consumer-em-rattle-para), e o H, que ficou de fora lá. As letras vêm do PR 104. A tabela vem da leitura dos testes no segundo commit. Os nomes sem outro lugar são grupos do `check_stops.py`, ou testes do consumer daquela coluna.

- **(parte):** só uma parte do programa, como o leitor ou o código que salva.
- **(à mão):** rodado à mão nesta comparação, e não no CI.
- O CI não tem o compilador do Rattle, então toda a coluna dele só roda no mini PC.

| Caso | Python | Go | Rattle |
|---|---|---|---|
| `A` começo do log apagado | Nenhum | `TestNotInLog` (parte) | `another_log` |
| `A` log mais curto do que o que foi salvo | `test_another_log`, que muda o offset salvo | `TestNotInLog` (parte) | `another_log` |
| `B` tópico que não existe | `no_topic`, `test_a_topic_that_never_comes` (parte) | `TestTopicThatIsNotThere` (parte), `no_topic` (à mão) | `no_topic` |
| `C` dois programas juntos | Nenhum. Com o offset mudado à mão: `test_somebody_else_moves_the_offset` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `together` |
| `C` linha do offset apagada | `test_somebody_else_moves_the_offset` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `together` |
| `D` recusa de outro log | `test_another_log_with_the_same_name` (parte) | `TestSomebodyElseMovesTheOffset` (parte) | `another_log` |
| `E` sem permissão, `42501` | `test_which_errors_pass` (parte), sem banco | Nenhum | `refused_by_postgres` |
| `E` tabela que falta, `42P01` | `test_which_errors_pass` (parte), sem banco | `TestWhichErrorsPass` (parte), sem banco | `refused_by_postgres` |
| `F` transação cancelada | `test_records_of_a_transaction_that_was_cancelled`, `cancelled` | `TestMarksOfTransactions` (parte), `cancelled` (à mão) | `cancelled` |
| `G` as linhas perdidas são contadas | `full_log`, `test_a_full_pipe_waits_for_nobody` (parte) | `TestLostLines` (parte), `TestPipeThatFillsUp` (parte), `full_log` (à mão) | `full_log` |
| `H` cota | Nenhum | Nenhum | `check_kafka.py` (parte) |
| `H` lote comprimido | Nenhum | Nenhum | `check_kafka.py` (parte) |
| `I` senha errada, uma tentativa | `test_a_wrong_password` | `TestStops` | `refused_by_postgres`, também 3 segundos depois |
| `J` aviso do Kafka de novo a cada 30 s | `no_topic`, só para o tópico que falta | `no_topic` (à mão), só para o tópico que falta | `kafka_long`, `no_topic` |
| `K` espera que dobra até 30 s | Nenhum. Só a espera de 1 segundo: `test_the_program_in_this_process` | Nenhum. Só até 2 segundos: `TestSignal` | `postgres_late` |
| `L` SIGINT | `test_a_signal_during_an_outage`, `cancelled` | `cancelled` (à mão) | `cancelled` |
| `M` nenhuma senha no log | `test_a_wrong_password`, todo programa que os scripts iniciam | `TestWrongPassword` (parte), todo programa que os scripts iniciam (à mão) | todo programa que os scripts iniciam |
| `M` nenhum texto de mensagem recusada no log | `full_log` | `full_log` (à mão) | `full_log` |

**Os testes que faltam não foram escritos.** A revisão geral decide quais valem a pena.

## A auditoria do projeto inteiro

27/12/2026, na `main`, no commit `a3d19e9`. O projeto inteiro foi comparado com os seus textos: o producer e os três consumers, os clientes e as especificações em Rattle, as tabelas, os scripts, os testes, o CI e os documentos. A auditoria só relata. Cada correção é um pull request próprio.

**Não foi achado nenhum defeito que perca, repita ou salve dados errados,** nem segredo em arquivo ou no log. O que apareceu foram testes fracos, textos atrasados e código repetido.

| O que foi achado | Quem corrige |
|---|---|
| Nada mostra que o `no_topic` vê um consumer que não avisa. O CI passaria se alguém tirasse essa verificação de novo | A sessão do Python |
| O `check_try.py` com o nome de um grupo que não existe disse `0 of 0 cases` e saiu com o código 0. O `check_consumer.py`, o `check_outages.py` e o `check_stops.py` deixam um nome errado de fora em silêncio | A sessão do Python |
| As listas dos erros do Kafka que passam só são testadas em parte, em Python e em Go. Em Go, os limites de 5, 30 e 60 segundos também não são testados | As sessões do Python e do Go |
| O job `test` leva até uns 8 minutos dos seus 10, e duas das suas três partes terminam de 90 a 200 segundos antes da outra | A sessão do Python |
| Nenhuma verificação compartilhada roda com o consumer em Go no CI | A sessão do Go |
| Um feed todo errado põe um pedaço do seu texto no log do producer, em várias linhas | A sessão do Python |
| Comentários em Rattle que dizem mais do que está provado | A sessão do Rattle, com o formato novo |
| O `docs/metrics.md` tem números velhos e conta os programas auxiliares de dois jeitos | A sessão do Rattle, depois dos comentários |
| O README, o site e outras páginas falavam do consumer como algo por vir. Três decisões não diziam que outras as mudaram. A arquitetura não explicava o consumer | O pull request desta seção |

**Os comentários que diziam mais do que a prova:** o `save`, do cliente PostgreSQL, dizia "não salvo" se nenhum byte do `COMMIT` saiu, e o que está provado é "não se sabe". O `run`, do cliente Kafka, e o `say`, do log do consumer, prometiam coisas que só os testes veem. O código dos três está certo. O compilador prova o código, e ninguém prova um comentário: isso foi achado na leitura de cada um ao lado do seu contrato.

**A gramática dos comentários** foi conferida uma vez com o LanguageTool, em uns 460 arquivos. O único erro real foi um artigo do inglês, em dois lugares. Isso não vai para o CI: deu quase 1.900 avisos, quase todos de nomes do código.

**Não conferido:** nenhum contêiner e nenhuma prova rodaram na auditoria. Muitos testes e quase todas as provas não foram lidos, nem as traduções palavra por palavra. A causa da memória que sobe mais um pouco foi procurada no código e não foi achada: não é conhecida.

## Os comentários do código em Rattle

27/12/2026, no mini PC. A revisão geral começa aqui. Os comentários com lista passam para o formato dos do Python, em três partes, cada uma em um PR. Cada contrato foi lido antes de reescrever o comentário.

- **Só comentários mudam.** Sem as linhas que começam com `///`, cada arquivo é idêntico ao da `main`.
- **O que não tem nome no Python** ganha um bloco próprio, sempre com o mesmo nome: `System calls:`, `Always:`, `Time:`, `Signals:`, `Not proved:`, `Not checked:` e `Up to who calls:`.
- **`Always:`** tem o que está provado de toda chamada, como nunca entrar em pânico. O que o contrato não diz fica em `Not proved:`.
- **Uma função que não pode falhar** diz `Nothing.` em `Raises:`, como os comentários antigos também diziam.

**Kafka: 25 comentários em 15 arquivos.** Os três pacotes, `client`, `codec` e `crc32c`, tinham listas. Nenhum defeito foi achado no código nem nos contratos. Estes 11 comentários antigos diziam mais do que está provado:

| Função | O que dizia | O que está provado |
|---|---|---|
| `run` | Configurações erradas são recusadas antes de qualquer conexão e sem nenhum aviso | Só que elas dão `Refused`, com o motivo. O contrato não diz que configurações boas nunca são recusadas |
| `run` | `asked` é o offset do último pedido ou do próximo, e depois de um erro que passa o cliente se conecta de novo a partir dali | Só que não há nada para o programa entre `saved` e `asked` |
| `save` | Depois de um sinal não há outra chamada | Nada sobre sinais |
| `open` | Depois de qualquer erro o socket é fechado | Sem um socket do Linux, não há nada para fechar |
| Os seis decodificadores do codec | Todo erro tem o campo e a posição | `Trailing` e oito erros de um lote, de um registro ou de uma tag só têm a posição, e `UnsupportedVersion` não tem nenhum dos dois |
| `api_versions_request` | Os campos são os dos arquivos JSON do Kafka | Os campos são os da especificação, que foi escrita a partir dos arquivos |
| `crc32c` | A definição bate com o CRC do Kafka | Ela dá os exemplos da RFC 3720. O do Kafka é um teste |

Um comentário dizia menos do que devia: `ask` também dá `Broken` depois de um sinal, ou se o tempo passa.

**PostgreSQL: 34 comentários em 15 arquivos.** Os quatro pacotes, `client`, `codec`, `scram` e `session`, tinham listas. Nenhum defeito foi achado no código nem nos contratos. Estes 8 comentários antigos diziam mais do que está provado, ou outra coisa:

| Função | O que dizia | O que está provado |
|---|---|---|
| `save` | `NotSaved` se nenhum byte do COMMIT foi entregue ao Linux, e nenhum sinal a interrompe | `NotSaved` só se o COMMIT nunca foi entregue para envio, ou se o PostgreSQL o recusou. Depois disso é `NotKnown`, mesmo que nenhum byte tenha saído. Que o `poll` ignora um descritor -1 vem do Linux |
| `lost` | `NotKnown` se o COMMIT foi enviado, também em parte | O mesmo que em `save`: também se nenhum byte saiu |
| `answer` | Um número errado de iterações é visto antes de um texto aleatório ou de um `Salt` errado | Ele é visto depois deles |
| `open` | Uma senha errada dá `28P01` | Isso vem do PostgreSQL, e só está testado |
| `close` | Nenhum sinal interrompe a despedida | O mesmo que em `save`: vem do Linux |
| `passes` | Com qualquer outro código, o mesmo erro voltaria | Só quais códigos estão na lista |
| `first_message` | O PostgreSQL usa o nome da primeira mensagem da conexão | Só que o nome vai vazio |
| `write_bind` | Nada nos valores é lido como SQL | Eles vão em uma parte própria da mensagem. O que o PostgreSQL faz com eles não está provado |

- **Alguns diziam menos do que deviam.** `next` omitia alguns motivos de `Body`, `open` e `read` omitiam o tempo que acaba, e `hear_entry` omitia o cliente sem senha.
- **Os padrões:** os comentários de SHA-256, HMAC, PBKDF2, Base64 e SCRAM agora dizem que a especificação só foi comparada com o padrão por exemplos.

**O resto: 51 comentários em 18 arquivos.** O `consumer` tem 14 em 10 arquivos, o `wire` 24 em um, o `line` 8 em dois, o `log` 2 em dois, o `event` 2 em dois, e o `here` um. Nenhum defeito foi achado no código nem nos contratos. Estes 9 comentários antigos diziam mais do que o contrato deles prova:

| Função | O que dizia | O que está provado |
|---|---|---|
| `say` | Devolve `true` se a linha saiu inteira | Só que o `true` vem com 0 linhas perdidas na conta. Não que a linha é esta, nem que ela saiu |
| `connect` do `line` | Depois de qualquer erro o socket é fechado | Sem um socket do Linux, não há nada para fechar |
| `start` | 8 segundos para tudo, e nenhum lugar se nada nunca foi salvo | O fim pode vir um pouco depois: só a despedida tem 1 segundo. E só que o banco respondeu sem nenhuma linha |
| `try_part` | Só duas coisas podem atrasar o fim, e nenhum sinal interrompe uma transação | O cálculo da senha também pode. Que o `poll` ignora um descritor -1 vem do Linux |
| `write` do `log` | A parte de uma linha que o Linux aceitou fica lá, e a próxima linha segue dali | Só quais chamadas ele faz. O resto vem do Linux |
| `rows` | Qualquer outro número de linhas desfaz a parte | Só que o comando pede exatamente 1 linha. Quem desfaz a parte é o cliente e o PostgreSQL |
| `saved_up_to` | O que o banco tem é sempre o offset depois do último registro salvo | Nada sobre o banco |
| `take_part` e `read` | O consumidor para em uma versão desconhecida | Só que eles dão o número da versão. Parar é com quem chama |

- **Alguns diziam menos do que deviam.** `write` omitia o relógio antes de 1970, `deadline_in` o maior momento, `wait_for_it` uma resposta do `poll` que não quer dizer nada, e `try_part` que a conexão pode estar fechada também depois de `Saved`.
- **Três comentários das duas primeiras partes mudaram de novo,** em três arquivos: `close` e `save` do cliente do Kafka e `save` do cliente do PostgreSQL não tinham `Raises:`. Se a falha é uma das respostas, ele diz `Nothing besides those answers.`
- **Uma especificação muda, só em um comentário:** `a RST` agora é `an RST` em `line/specs/Socket.antt`.

**No total: 110 comentários em 48 arquivos,** e 28 deles diziam mais do que está provado, ou outra coisa.

**O que isso ensinou.** O formato novo foi pedido só para facilitar a leitura. Mas, em um parágrafo, uma frase provada e outra que só é verdade parecem iguais. Com `Returns:`, `Raises:` e `Not proved:`, cada linha precisa de um lugar, e para escolher é preciso perguntar o que o contrato diz. Essa pergunta achou a maioria dos 28.

- **Uma segunda leitura também ajudou.** Uma auditoria leu os comentários com os contratos do lado e achou as configurações recusadas de `run`, o COMMIT de `save` e o `true` de `say`. Depois do de `save`, o mesmo erro foi achado em `lost`.
- **Ninguém prova um comentário.** O compilador prova que o código faz o que o contrato diz. Ele não lê o `///`, então um comentário pode estar errado com tudo verde. Só vê isso uma pessoa ou uma revisão que leia os dois.
- **Nenhum dos 28 escondia um defeito no código.** O código fazia o que o contrato diz, e o comentário prometia mais, ou outra coisa. Mas quem confia no comentário e não lê AnTT contaria com uma promessa que ninguém provou.

## As verificações recusam um grupo que não existe

27/12/2026. A auditoria do projeto não achou defeito nos dados. Achou alguns nas verificações, e cada um foi confirmado no código antes.

- **Um nome de grupo errado.** O `check_try.py` só com um nome errado dizia `0 of 0 cases` e saía com código 0. O `check_consumer.py`, o `check_outages.py` e o `check_stops.py` quebravam com um erro do Python. Com um nome certo ao lado do errado, os quatro ignoravam o errado. Agora um nome que não é de nenhum grupo encerra a verificação antes de iniciar qualquer coisa, e zero casos é uma falha.
- **Uma função só.** As linhas que mostram `ok` ou `WRONG` e escolhem o código de saída estavam em cinco scripts. Agora estão em `verdict`, no `check_sql.py`, e a escolha dos grupos está em `named`.
- **Um consumer mudo.** Nenhum teste mostrava que o `no_topic` o vê. Agora há um teste para isso, sem nenhum servidor: um programa pequeno escreve um log com as horas que o teste diz. Ele também tenta avisos que vêm cedo demais, tarde demais ou uma vez só, e logs do `kafka_long` e do `postgres_late`. No `check_consumer.py`, o `without_kafka` ganhou o mesmo. Os outros grupos precisam de um servidor real para dizer algo, e por isso ficam como estavam.
- **O `docker()` não era igual nos dois lugares.** As duas funções falhavam com erros diferentes, e o `check_kills.py` esperava por um deles enquanto o PostgreSQL volta. Agora ele espera pelo que ficou. O `free_ports` também é um só.
- **Coisas pequenas:** 12 funções internas ganharam docstring, e três entradas sem uso saíram do `text_check.toml`. `a RST` continua em um comentário do `rattle/line/specs/Socket.antt`, porque o `rattle/` não mudou aqui.

**Visto falhar:** com o `no_topic` de antes da [correção](#o-consumer-em-python-avisa-que-o-tópico-não-existe), os quatro logs errados de um tópico ausente passam, e o teste falha. Outras sete quebras foram vistas: os nomes sem recusa, zero casos como certo, um caso errado como certo, o tempo entre dois avisos do Kafka, as esperas reais pelo PostgreSQL, avisos repetidos sem Kafka, e o erro antigo no `check_kills.py`.

## Três correções pequenas no consumer em Go, depois da auditoria

27/12/2026, em um contêiner na nuvem com 4 núcleos. A auditoria do fim da fase achou três pontos no Go. Os três eram verdade no código.

- **Os erros do Kafka que passam:** os testes só tinham tentado um dos 8 da [decisão 21](../adr/0021-how-long-to-wait-and-when-to-stop.pt-BR.md). Agora o `TestEveryErrorOfKafka` dá ao leitor cada erro do Kafka, pelo número: os 8 passam, os 3 de um tópico ausente esperam o seu limite, e os outros param o leitor. O número 1 fica de fora, porque pergunta a um Kafka real, e está no `TestNotInLog`. O `TestDefaultLimits` tem os 5, 30 e 60 segundos do programa.
- **Uma linha que prometia outra tentativa:** se o sinal chegava durante uma tentativa que falhava, o log dizia `trying again in 1 s`, e depois que o programa parou. Agora não há essa linha, como em Rattle ([decisão 61](../adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md)). O teste corta a conexão de uma parte que está sendo salva, depois do sinal.
- **Um teste de um texto que ninguém lê:** um comentário dizia que `unknown version 2 of the message` vai para o log. O log tem outra frase, `offset 96: version 2 is unknown`, que o `TestSharedTopic` confere. Por isso o teste saiu.

**Quebrado de propósito,** uma mudança de cada vez:

| O que foi mudado | O que viu |
|---|---|
| Cada um dos 8 erros e dos 3, tirado da sua lista | `TestEveryErrorOfKafka`, nas 11 vezes |
| Uma mensagem corrompida passa | `TestEveryErrorOfKafka` |
| Cada um dos três limites, com 1 segundo a mais | `TestDefaultLimits` |
| O código de antes, com a linha depois do sinal | O teste novo do sinal, e nenhum outro do pacote |
| Outro número na versão desconhecida | `TestSharedTopic`, sem precisar do teste que saiu |

## Os comentários do código em Go

27/12/2026, em um contêiner na nuvem. O mantenedor quer o formato dos comentários do Python também no Go, como em Rattle. O código de cada função foi lido antes de o comentário dela ser escrito de novo.

- **41 comentários em 13 arquivos** têm agora `Args:`, `Returns:` e `Raises:`, e blocos como `Time:` e `Up to who calls:` onde é preciso. Uma função óbvia fica com a sua única frase, e assim também os testes e o pacote `servers`, que só eles usam.
- **Só comentários mudam.** O parser do Go leu os 35 arquivos sem os comentários, antes e depois, e o que ele imprimiu é igual.
- **Nenhum defeito foi achado no código.** Estes 6 comentários antigos estavam errados, ou deixavam algo de fora:

| Função | O que o comentário dizia | O que o código faz |
|---|---|---|
| `kafka.New` | Cada problema que passa vai para `warn` | Cada tipo vai só uma vez em uma queda, e de novo depois de 30 segundos |
| `kafka.New` | O leitor começa depois de uma posição | Ele começa no último record que foi salvo, e não o entrega |
| `Reader.Close` | Ele termina as conexões | Ele espera 500 ms, e a biblioteca ainda pode estar fechando |
| `Reader.question` | A conta recomeça em dois casos | Há um terceiro: o tópico está ausente |
| `Reader.problem` | Não dá erro se este passa | Nem enquanto o tópico está ausente há menos de 60 segundos |
| `Store.savePart`, `Store.write` | Uma linha que já está lá leva a uma nova leitura do offset | Um offset que outra pessoa moveu também leva, sem essa linha |

**O que não é conferido:** nenhuma ferramenta compara um comentário com o código. Só quem lê os dois vê um erro.

## O que a auditoria achou no consumer e no producer

27/12/2026. Quatro coisas, cada uma confirmada antes no código. A última veio do CI, e não da auditoria.

- **Os erros do Kafka não tinham teste.** Nada conferia os 8 códigos que passam, pelo [ADR 21](../adr/0021-how-long-to-wait-and-when-to-stop.pt-BR.md), nem os que contam como tópico ausente. Agora um teste do consumer em Python lê os códigos do ADR. Ele também tenta os que param, um erro fatal, e que os 60 segundos recomeçam se o Kafka tem outro problema.
- **Uma linha sobre uma tentativa que não viria.** Se um sinal chegava durante uma gravação que falhava, o de Python escrevia `trying again in 1 s`, e então saía. Agora não escreve nada, como o de Rattle ([ADR 61](../adr/0061-what-the-program-carries-to-the-next-part.pt-BR.md)), e o `docs/consumer.pt-BR.md` diz isso. O de Go tinha a mesma linha, e a parte dele veio [antes](#três-correções-pequenas-no-consumer-em-go-depois-da-auditoria), na PR 109.
- **Um pedaço do feed no log.** Se o feed inteiro vinha errado, o producer escrevia o erro do `pydantic` como ele era: várias linhas, com uma parte do texto. Agora o `explain` o escreve, em uma linha e sem nenhum valor, como já fazia para um evento. Os outros erros de uma leitura também começam com o seu tipo, como `HTTPError`.
- **Um lote que veio em dois.** No CI da PR 111, o caso `5 an unknown version` do `check_kafka.py` queria três registros em um lote e achou 2 lotes. O `flush` não espera o `linger.ms`, e por isso a `librdkafka` pode enviar o primeiro registro sozinho. Com o broker simulado dela, isso aconteceu em 52 de 60 tentativas, e em 48 de 60 com o tópico já conhecido e o processador ocupado. Com um Kafka real, aqui, não aconteceu em 300 tentativas, a maioria com o processador ocupado, então o CI é o único lugar em que o caso falhou sozinho. Agora o script escreve os bytes do lote, e nada pode dividi-lo.

Com um producer que envia cada registro sozinho, que é o pior caso, `5 an unknown version` e `9 a compacted topic` falhavam antes e passam agora. O segundo tinha o mesmo problema: sem nenhum lote de mais de um registro, não havia buracos. O `11 compression` passa nos dois, porque não conta lotes.

**Visto falhar:** 17 quebras, todas em Python, entre elas cada um dos 8 códigos e cada um dos 3 de um tópico ausente.

## O comentário de cada função em Go

27/12/2026, em um contêiner na nuvem. A regra nova do mantenedor: toda função tem um comentário com os blocos que valem para ela, sem exceção para as internas, o pacote `servers` e os testes. E quem muda uma função muda o comentário dela no mesmo pull request.

- **147 funções não tinham blocos,** ou não tinham todos. Agora têm. O código de cada uma foi lido antes, e nenhum defeito foi achado nele.
- **O único código que mudou é o verificador,** em `go/internal/style`. Os outros arquivos, sem os comentários, são iguais antes e depois.
- **O `scripts/check_go.sh` agora falha** se falta um comentário ou um bloco, ou se um bloco está lá à toa. Ele também compara os nomes em `Args:` com os parâmetros, na ordem deles: um que falta, que sobra ou que mudou falha.
- **O que não conta como argumento:** o `t`, o `b` e o `m` de `testing`, e os que não têm nome, que a função não usa.
- **`Raises:` é para aquilo com que a própria função falha.** Uma função que só faz um erro para outra dar tem esse erro em `Returns:`. Uma função auxiliar que para o teste diz isso na sua frase.

**Quebrado de propósito.** O `TestWrongComments` tem 14 funções com um comentário errado e 3 com um certo. Cada regra da verificação foi depois tirada, uma de cada vez, e o teste sempre falhou. Nos arquivos reais, um argumento que mudou de nome, um que faltava, um a mais e um `Returns:` que faltava foram todos vistos.

**O que a verificação não vê:** se uma frase é verdade. Só quem lê o código ao lado dela vê.

## O consumer em Python passa por todos os grupos do check_stops.py

27/12/2026. No CI, ele só passava por três dos oito grupos. Os outros cinco olhavam frases que são só do consumer em Rattle, ou mediam esperas. Agora ele passa por todos, com servidores reais.

| Grupo | Do que precisou |
|---|---|
| `postgres_late` | Nada |
| `kafka_long` | Deixar de fora o fim de um aviso da `librdkafka`, que tem um tempo que muda |
| `refused_by_postgres` | As suas palavras para três erros do PostgreSQL |
| `another_log` | As suas palavras para um offset fora do log, e os avisos que podem vir antes de parar |
| `together` | Ver o que o seu cliente pede ao Kafka |

- **As palavras estão em um lugar só,** `Words`, no `check_stops.py`. As do programa em Rattle são o padrão, letra por letra, e por isso ele é conferido como antes. O teste põe as do Python no lugar delas. Cada uma é uma frase que o `docs/consumer.pt-BR.md` permite.
- **O cliente saía do intermediário.** Dois grupos olham o que passa entre o programa e o Kafka. A `librdkafka` segue para o endereço que o Kafka informa, e por isso saía do intermediário depois da primeira pergunta. Para ela, o intermediário agora troca essa porta pela dele. Para o de Rattle ele continua sem mudar nada.
- **No CI,** quatro grupos rodam de cada vez, para haver 8 servidores, e não 16.
- **O `together` falhou uma vez no CI,** na terceira execução, e o erro era da verificação. Ela para um programa no meio, e tomava uma nova pergunta ao Kafka como sinal de que os três primeiros registros estavam prontos. A `librdkafka` pergunta sozinha, antes de o programa os ter. Aquele programa tinha começado 1,3 segundo depois do outro, e por isso foi parado cedo demais, e depois recebeu quatro registros de uma vez. Ele disse a frase certa para isso: `not from 0 to 4`, e não `from 3 to 4`. Com o mesmo atraso, o grupo falhou 3 vezes em 3. Agora a verificação espera antes o programa dizer que passou dos três, e passa 3 vezes em 3. O de Rattle só pergunta depois de salvar, e por isso nada muda para ele.

**Visto falhar:** sete cópias erradas do programa, cada uma no caso que olha aquilo. Elas tinham a maior espera de 20 segundos, o aviso de novo depois de 20, nenhuma comparação com o último registro, nenhum limite na frase, nenhuma atenção a um offset que outra pessoa moveu, e uma nova tentativa depois de falta de permissão e depois de uma senha errada.

**Não conferido:** o programa em Rattle com o script como está agora. As palavras e o intermediário dele são os mesmos, mas só a máquina que tem o compilador pode executá-lo.

**Também não conferido:** uma máquina muito ocupada. O `postgres_late` mede as esperas com 0,5 segundo de folga, e no CI ele roda ao lado de outros três grupos. A regra é que o que mede tempo roda sozinho, então essa folga pode ser curta ali. Ele passou na primeira execução, em que o job inteiro levou 240 segundos.

## O comentário de cada função em Rattle

27/12/2026, no mini PC. A mesma regra do Go, para as 1.011 funções de `rattle/`.

- **483 funções não tinham os blocos que valem para elas,** ou não tinham todos, e 14 delas não tinham nenhum comentário. Agora têm, em uma série de pull requests que acaba neste, o quinto. O código e o contrato de cada uma foram lidos antes, e nenhum defeito foi achado neles.
- **O código é o mesmo.** Sem as linhas que começam com `///`, cada arquivo é idêntico ao de antes.
- **O que não está provado vai em `Not proved:`,** também nas funções internas. As frases do log e quase todo o `program.rt` não têm contrato sobre o que fazem, e os comentários dizem isso.
- **O `scripts/scan_rattle.py` agora falha** se falta um comentário ou um bloco, ou se um bloco está lá à toa. Ele também compara os nomes em `Args:` com os argumentos, na ordem deles. Ele não precisa do compilador, então o CI também o roda.
- **O que ele não conta:** o `self` e os argumentos sem nome. Um bloco que só diz `Nothing` pode ficar, porque uma função pública que não pode falhar tem de dizer isso em `Raises:`.

Estes 7 comentários antigos estavam errados:

| Função | O que dizia | O que o código faz |
|---|---|---|
| `work` do consumer | Um sinal só é visto entre duas partes | Ele também para uma tentativa que abre uma conexão e lê o offset |
| `next_part` do consumer | A parte tem de estar depois do offset do banco | Ela pode estar nesse offset, que é o próximo a salvar |
| `reason` de `line` | Um erro é de uma conexão perdida, ou um defeito | `Lost` é também para o que falta ao Linux por um momento, como memória |
| `told_offset` do `saver` | Um texto que diz que não há offset | Diz `null` para uma linha com qualquer outra coisa, ou quantas linhas há |
| `with`, nos testes de `event` | Os bytes mudam a partir de um lugar | Só mudam tantos quantos são os novos |
| `with_headers`, nos testes do codec do Kafka | Faz um registro, com um argumento que não existe | Faz um lote inteiro |
| `refused`, nos testes de Base64 | O texto não tem bytes | Diz se o `decode` recusa o texto |

Outros três não estavam errados, mas incompletos: `decode_records`, `skip_tagged_fields` e a leitura de ApiVersions diziam só um dos dois erros de um varint. Ele pode ser longo demais, e o valor dele também pode não caber no número.

**Os comentários novos também tiveram erros.** Dois diziam mais do que está provado: onde fica o `input` depois de um erro, em `wire`, e que o offset só anda se algo foi salvo, em `after` do consumer. Outros dois diziam que uma função não tem contrato, e ela tem um pequeno. O primeiro foi visto em uma segunda leitura dos contratos, e os demais pelo mantenedor. Nenhuma verificação vê isso.

**Quebrado de propósito.** O teste do `scan_rattle.py` tem 15 funções com um comentário errado e 11 textos que têm de passar. Cada uma de 20 partes da verificação foi depois tirada, uma de cada vez. Na primeira vez, o teste não viu uma delas, a do bloco com título e nada embaixo, e agora vê. Em uma cópia de um arquivo real, um argumento que mudou de nome, um que faltava, um a mais, um `Returns:` que faltava e um arquivo sem comentários foram todos vistos.

**Os programas em Rattle foram testados de novo,** com servidores reais, na `main` do commit `eed756c`. As verificações rodaram uma de cada vez, sem mais nada junto:

| Verificação | Programa | Casos que passaram |
|---|---|---|
| `check_kafka.py` | `reader` | 15 de 15 |
| `check_stops.py` | `consume` | 67 de 67 |
| `check_outages.py` | `consume` | 107 de 107 |

Isso fecha o primeiro "Não conferido" da seção anterior a esta: o programa em Rattle passa com o `check_stops.py` como ele está agora.

## O consumer em Go também passa por todos os grupos do check_stops.py

27/12/2026, em um contêiner na nuvem com 4 núcleos. A auditoria viu que nenhum grupo do `check_stops.py` rodava no CI com o programa em Go: eles só tinham sido rodados à mão. Agora os oito rodam, com servidores reais.

- **Nenhuma diferença foi achada no programa.** Ele passou nos 68 casos na primeira vez, e nada em `go/` muda.
- **As palavras dele** estão no teste, ao lado das do Python: cinco frases do `franz-go` e do `pgx`, que o `docs/consumer.md` permite. Ele não tem nenhuma outra exceção. Em 14 execuções do `another_log`, 12 delas quatro de cada vez, ele não deu nenhum aviso antes de parar, então o teste não permite nenhum.
- **O `together` também espera por ele.** O `franz-go` também pede mais por conta própria, como o `librdkafka`. Mas ele nunca sai da porta que recebeu, então o `relay` não muda nada para ele, como para o programa em Rattle. São agora dois campos de `Words`, `asks_ahead` e `leads`. As linhas que a verificação espera, com `next offset 3` ou `from offset 3` no fim, são as que o programa em Go escreve.
- **Onde roda:** no job `go`, depois do `check_go.sh` e não ao lado dele, porque o `postgres_late` e o `kafka_long` medem quanto o programa espera. Quatro grupos rodam de cada vez, então há 8 servidores, um Kafka e um PostgreSQL para cada grupo.
- **Quanto custa:** no CI, o job `go` levou 342 segundos, e 159 deles são do passo novo. Antes, ele levou 152 e 185 em duas execuções. O mais longo ainda é o `test`, com 378, então o CI inteiro não demora mais.

**Visto falhar:** dez cópias erradas do programa, cada uma pelo grupo que olha para aquilo:

| O que foi mudado | O que viu |
|---|---|
| A espera mais longa é de 20 segundos | `postgres_late` |
| O mesmo aviso do Kafka sai de novo depois de 20 segundos | `kafka_long` |
| Ele nunca sai de novo | `no_topic` |
| O primeiro record não é comparado com o último que foi salvo | `another_log` |
| A frase não tem os limites do log | `another_log` |
| Um offset depois do fim da parte não é olhado | `together` |
| Um erro de falta de permissão passa | `refused_by_postgres` |
| Uma senha errada passa | `refused_by_postgres` |
| As linhas perdidas só são contadas até 9 | `full_log` |
| Só os records de transações terminadas são lidos | `cancelled` |

**Não conferido:** o programa em Rattle com os dois campos novos de `Words`. Só a máquina com o compilador pode rodá-lo.

## O comentário de cada função em Python

27/12/2026, em um contêiner na nuvem. A mesma regra do Go: toda função tem um comentário com os blocos que valem para ela, também as internas, os programas de ajuda e os testes. Uma `fixture` do `pytest` é um argumento como qualquer outro.

- **Em 696 funções faltava algo:** 287 em `python/`, quase todas testes, e 409 em `scripts/`. Agora não falta, em duas partes, cada uma com o seu pull request. As funções do `check_rattle.sh` e do site têm os mesmos blocos.
- **Só comentários mudaram.** Sem os comentários, cada arquivo é igual ao da `main`, também no layout. Um script comparou os dois em cada commit.
- **O `scripts/check_comments.py` agora falha** se um arquivo, uma classe ou uma função não tem comentário, ou se um bloco falta ou não vale. Ele também compara os nomes em `Args:` com os da função, na ordem deles. Ele roda no CI em menos de um segundo.
- **`Raises:` também diz o que vem de uma função chamada,** como no produtor, onde o erro de `on_delivery` sai pelo `flush`. Isso foi procurado uma vez, seguindo as chamadas, e a verificação não faz isso.
- **Da verificação do Rattle** ele tem a forma e as palavras. O código que lê uma função é outro, porque o próprio Python sabe ler Python, com `ast`.

Alguns comentários antigos estavam errados:

| Função | O que o comentário dizia | O que o código faz |
|---|---|---|
| `at_commit` em `check_try.py` | Diz se a conexão continua | Ela nunca continua |
| `load` em `measure_consumer.py` | Faz este número de registros | Pode fazer até dois a mais |
| `test_physical_limits_are_not_checked_here` | O validador em Rattle recusa o valor | Os três consumidores recusam |

**Visto falhar:** cada regra da verificação foi quebrada, uma por vez, de 22 jeitos, e um teste falhou em cada um. Um deles passou no começo: um título sem nada embaixo contava como um bloco. Agora não conta.

**O que não é conferido:** se uma frase é verdade, e se uma função que só chama algo que falha diz isso em `Raises:`. As funções do `check_rattle.sh` e do site não têm verificação: só quem lê vê se falta um bloco.

## O código repetido em Rattle que a auditoria achou

27/12/2026, no mini PC. A lista tinha sete repetições. Seis saíram, cada uma em um commit, com 115 linhas que entram e 197 que saem. Nenhuma especificação muda, e nenhum `ensures` do consumer ficou mais fraco.

| O que se repetia | O que foi feito | Linhas |
|---|---|---|
| O fim de uma resposta do Kafka, onde nada pode sobrar | `nothing_left`, em `compact.rt`, para as quatro respostas e para a de um broker que não aceita ApiVersions v3, que tinha o mesmo fim | 1 a menos |
| Quatro leituras de um número em `classic.rt` | Elas usam `read_i16_field` e `read_i32_field` | 29 a menos |
| Se um texto é ASCII imprimível, no consumer e no cliente do PostgreSQL | O consumer chama `usable`, que o cliente agora torna pública. Não precisou de um lema novo | 21 a menos |
| O limite de uma mensagem, em dois arquivos do consumer | Está só em `place.rt` | 1 a menos |
| `told_broken`, nos quatro programas dos testes | Uma biblioteca pequena, `rattle/line/telling`, só para eles | 22 a menos |
| O lema `some_same`, em dois arquivos | A biblioteca do AnTT já o tem, como `some_inj`. Uma terceira cópia, em `event`, também saiu | 8 a menos |

**O que fica: `read_answer` confere de novo o número da resposta.** No cliente de hoje isso nunca acha nada, porque `heard` já recusou uma resposta com outro número. Isso foi provado, mas em um rascunho que não está no repositório: não há um lema desses para procurar. A conferência fica porque `read_answer` é pública, e tem de se proteger sem a ajuda de quem a chama. Tirá-la também mudaria uma especificação aprovada.

**Quebrado de propósito,** e recusado pelo compilador: uma `nothing_left` que deixa passar um byte, um Fetch sem essa chamada, e um consumer que pergunta sobre nenhuma senha.

**Testado de novo,** uma verificação de cada vez: as 13 dos programas, com servidores falsos e reais, passaram em todos os casos. Depois o `check_stops.py` rodou mais uma vez, sozinho, com os dois campos novos de `Words`: 67 de 67. Isso fecha o "Não conferido" da seção "O consumer em Go também passa por todos os grupos do check_stops.py".

### A velocidade, antes e depois

**Ela não mudou.** O programa antigo é o de `d36c719`, e o novo é o de `0c0e341`. O `measure_consumer.py` rodou sozinho, e todas as tabelas estavam certas no fim:

| Início | Programa | Carga | Três rodadas de 64.001 registros, por segundo | Uma de 300.000, por segundo | Pico de memória, em KiB |
|---|---|---|---|---|---|
| 18:39 | antigo | 0,93 | 2.741; 2.752; 2.769 | 3.444 | 26.580 |
| 18:43 | antigo | 0,92 | 2.782; 2.792; 2.749 | 3.480 | 29.276 |
| 19:07 | novo | 0,94 | 2.650; 2.720; 2.670 | 3.320 | 28.952 |
| 19:11 | novo | 1,46 | 2.702; 2.676; 2.694 | 3.370 | 27.220 |
| 19:16 | novo, perdida | 0,88 | 2.707; 2.779; 2.764 | 3.458 | 27.312 |
| 19:19 | antigo | 0,84 | 2.747; 2.733; 2.762 | 3.469 | 29.276 |
| 19:23 | antigo | 0,99 | 2.763; 2.726; 2.760 | 3.450 | 28.180 |
| 19:26 | novo | 0,95 | 2.756; 2.753; 2.756 | 3.444 | 27.948 |
| 19:30 | novo | 0,84 | 2.742; 2.724; 2.753 | 3.458 | 27.400 |
| 19:33 | antigo | 0,96 | 2.750; 2.749; 2.747 | 3.314 | 27.984 |
| 19:37 | antigo | 0,97 | 2.577; 2.601; 2.579 | 3.429 | 29.304 |

- **Antes da primeira linha** houve outra medida do programa antigo. Ela foi descartada, porque um script meu usava um processador ao mesmo tempo.
- **As duas primeiras do programa novo foram uns 3% mais lentas** do que as duas anteriores. Por isso os dois foram medidos de novo, intercalados.
- **A marcada como perdida não conta:** no começo dela, um script que conta linhas rodou ao lado. As seis depois dela são as comparadas, todas com a carga abaixo de 1.
- **Nessas seis, as medianas são** 2.747 registros por segundo no antigo e 2.753 no novo nas rodadas curtas, e 3.440 e 3.451 na longa. As diferenças são de 0,2% e 0,3%. As médias diferem em 1,5% e 1,0%, também a favor do novo, mas só pelas duas últimas do programa antigo.
- **A máquina varia mais do que o código.** Na última medida, o programa antigo perdeu 6% nas rodadas curtas, sem mais nada rodando que eu saiba. A causa não é conhecida.
- **O pico de memória também não é ganho nem perda.** O mesmo programa antigo teve 26.580 KiB em uma medida do começo e 29.276 na outra. O novo fica entre os dois.

**O `docs/metrics.md`** agora conta os programas auxiliares sempre do mesmo jeito, como testes, e o `consumer/program` como programa. Ele também diz que os totais são os do fim de cada fase.

## A segunda revisão do projeto inteiro

27/12/2026, na `main` em `566fef0`, depois das correções da primeira e antes das imagens. O projeto inteiro foi lido de novo contra os seus textos, em quatro partes: os três consumers lado a lado, as especificações de Rattle desde a Fase 2, os textos nos três idiomas, e o resto.

**Não se achou nenhum defeito que perca, repita ou grave dados errados.** Nenhuma especificação ficou mais fraca sem um motivo escrito. O que se achou está corrigido em um só pull request, como o mantenedor pediu:

| O que se achou | O que foi feito |
|---|---|
| O consumer em Python obedecia às variáveis do próprio PostgreSQL. Com `PGHOSTADDR=127.0.0.2`, ele foi a esse endereço | Ele as tira, como o de Go já fazia |
| O `check_rattle.sh` procura a palavra `axiom` no que a compilação escreve, e o Bazel não escreve nada quando reaproveita um resultado. Uma segunda execução dizia `no axiom` sem ter olhado | O resumo agora diz que essa saída é só do que foi provado agora. Para olhar tudo, `bazel clean` vem antes |
| O `scan_rattle.py` passava se não achava nenhum arquivo | Ele falha |
| Cinco textos diziam mais do que está provado, como o README sobre o fim de uma conexão. Isso vem do tipo, que o compilador não deixa um programa esquecer, e não de um contrato | Cada texto diz o que é |
| A regra de mudar a mensagem deixava de fora o consumer em Go | Ela o inclui |
| A decisão 56 não dizia que a decisão 58 a mudou, e algumas frases do README, do plano e da arquitetura já não valiam para os três consumers | Corrigido |
| Três diferenças raras entre os consumers não estavam escritas em lugar nenhum | A [página do consumer](../consumer.pt-BR.md) as tem |

**Por isso, as linhas `no axiom` das execuções anteriores não contam,** se o Bazel reaproveitou o resultado. O `scan_rattle.py` lê os nossos próprios arquivos toda vez, e não achou nenhum. Depois, tudo foi provado do zero, com um `bazel clean` antes, em 7 min 42 s, e a compilação não escreveu nenhum axioma.

**A primeira correção estava errada.** Era uma opção que o Bazel 9.3.1 não tem, e ela parava toda compilação de `rattle/`. Um ajudante disse que a tinha testado, e eu escrevi isso sem testar. A máquina que tem o compilador a recusou, antes do merge.

**Um caso do `check_outages.py` falhou uma vez,** na `main` em `566fef0`, em um dos 107. Depois de um `docker stop` do Kafka, não faltava salvar nada quando o log avisou da queda. O programa estava certo, e as tabelas também. O teste tinha uma conta errada: dizia que 15.000 records são mais do que duas entregas de 4 MiB, e uma delas tinha 9.500. Se todos chegam antes de o Kafka fechar, não falta nada.

Isso não se repetiu em 30 medidas, 10 delas com os outros grupos ao mesmo tempo. Em todas, o programa tinha recebido 12.000 records, e os salvou antes de avisar da queda, até 2,5 segundos depois de o Kafka fechar a conexão. Então não se sabe como aquela execução recebeu todos os 15.000. Agora são 40.000, mais do que quatro entregas cheias: em 10 daquelas medidas, ainda faltavam 28.000 a cada vez. Com eles, o `check_outages.py` passou nos seus 107 casos, em 86 segundos.

**Não conferido:** nenhum contêiner rodou nesta leitura. Os corpos das provas não foram lidos de novo, nem as traduções das decisões 1 a 38.

## A imagem do consumer em Go

28/12/2026, em um contêiner na nuvem com 4 núcleos, com o Docker 29.10.2. É a primeira das três imagens, como a [decisão 44](../adr/0044-when-docker-starts-it-again.pt-BR.md) pede, e as outras duas seguem a sua forma. Nada em `go/` mudou.

- **O que há nela:** o programa e mais nada, sem `shell`. Ele roda como um usuário sem nome, o número 65532. O programa tem 19,9 MB, e a imagem, 10,1 MB comprimida.
- **Como é construída:** em duas etapas, com o Go do `go.mod`. Uma lista ao lado do `Dockerfile` diz o que o Docker recebe: quatro itens de `go/` e mais nada, então o `.env` e o `.git` nunca entram.
- **A primeira forma falhou no CI.** O Docker recebia só a pasta `go/`, e o `Dockerfile` ficava fora dela. O Compose do CI não lê um arquivo de fora sem permissão, exceto se o comando roda de uma pasta acima dele. Aqui isso não apareceu, com um Compose mais novo. Agora o Docker parte da raiz do projeto, com essa lista.
- **Como inicia:** `consume-go`, um serviço do Compose com um profile próprio. Um `up` normal não o inicia.

**O teste** constrói a imagem e a inicia com esse mesmo serviço, um `.env` com aspas, e um Kafka e um PostgreSQL próprios. Este também é o teste que a decisão 44 deixou para o próprio consumer:

| O que aconteceu | O que o consumer fez | O que o Docker fez |
|---|---|---|
| 3.000 records | Salvou todos, e recusou os que tinha de recusar | |
| `docker stop` | Saiu com código 0, em menos de 5 segundos | Nada |
| Uma senha errada | Saiu com código 0, depois de uma conexão recusada no log do PostgreSQL | Nada |
| `kill -9` no meio de uma parte | Seguiu do offset 1.000, sem perder nem repetir nada | Iniciou de novo, uma vez |

- **O `kill -9` vai para o processo,** de fora. Depois de um `docker kill`, o Docker não o inicia de novo, porque alguém pediu aquele fim.
- **Nenhuma senha** está na imagem ou no histórico dela, nem o nome da variável de uma.
- **No CI,** é um job próprio, ao lado dos outros. Aqui, leva 43 segundos, com a construção da imagem.
- **Para as outras duas,** o teste tem uma lista de serviços: um nome a mais passa por tudo.

**Visto falhar:** dez mudanças, uma de cada vez: `restart: always`, `restart: no`, um `shell` em volta do programa, o usuário `root`, uma senha na imagem, uma rede própria, o tópico que não é entregue, uma imagem sem digest, outra versão do Go no `go.mod`, e o programa saindo com código 1.

**Não conferido:** um computador que reinicia de verdade, outra arquitetura além de `amd64`, e a imagem com limites de CPU e de memória, que são do ensaio.

## A imagem do consumer em Python

28/12/2026, no mesmo lugar. Ela segue a forma da de Go, e nada em `python/src/` mudou.

- **O que há nela:** o Python 3.15.3 sobre o Debian, os pacotes do `uv.lock` sem as ferramentas de desenvolvimento, e o código do consumer e do producer, porque o primeiro usa a mensagem e as configurações do segundo. Ela roda como `nobody`, que não pode escrever na pasta do programa.
- **O tamanho:** 68,1 MB comprimida, e 283 MB no disco. Os pacotes têm 73 MB. Ela não usa o Alpine porque o `confluent-kafka` não tem nada pronto para ele.
- **O código é copiado, e não instalado.** Instalar o projeto traria o `hatchling` e o que ele precisa, e o `uv.lock` não fixa as versões deles.
- **O `uv` só constrói.** Ele vem de uma imagem própria, também com digest, e não vai para a final. O programa inicia sem nada na frente, então o sinal do `docker stop` chega direto nele.

**O teste é o de Go,** com um nome a mais na lista. O consumer em Python passa por tudo na primeira vez: 3.000 records, `docker stop`, uma senha errada, `kill -9` no meio de uma parte, e nenhuma senha dentro. Aqui, leva 37 segundos. O teste mudou em dois lugares:

- **Uma linha que só tira arquivos pode ter um `*`.** A lista ao lado do `Dockerfile` deixa de fora o `__pycache__` que o Python faz ao lado do código. As linhas que deixam algo entrar continuam sem poder.
- **A versão do Python** tem de ser a do `.python-version`.

Antes disso, o `compare_consumers.py` rodou a imagem e o `uv run consume` nos seus dois tópicos, e os dois deixaram o mesmo.

**Visto falhar:** 13 mudanças, uma de cada vez. Na lista: o `.env`, o `.git`, tudo de `python/`, e nenhuma primeira linha que recusa tudo. Na imagem: outra versão do Python, nenhum digest, um `shell` em volta do programa, o usuário `root`, uma senha, e nenhum código do producer. E `restart: always`, `restart: no`, e o programa saindo com código 1.

**Não conferido:** o mesmo que na de Go. Além disso, a construção aqui usou a rede da máquina, por um proxy. A normal está no CI.

## A imagem do consumer em Rattle

28/12/2026, no mini PC, com o Docker 29.10.2. Ela segue a forma das outras duas. Nada em `rattle/` mudou, então as provas do [pull request 129](https://github.com/nielsencampos/rattle-streaming-poc/pull/129) são deste mesmo programa.

- **O que há nela:** o programa e mais nada. Ele tem 356.512 bytes, e a imagem, 128 kB comprimida. O programa não precisa de nenhuma biblioteca e não abre nenhum arquivo, então nada mais precisa estar lá. Ele roda como o usuário 65532.
- **Nada é compilado no Docker.** O `scripts/build_rattle_image.sh` copia o programa que o Bazel fez para uma pasta fora do Git, e constrói a imagem. O link do Bazel sai do projeto, e o Docker não o segue.
- **O comando recusa** uma mudança sem commit, um compilador ou um Rattle diferente dos que estão no `check_rattle.sh`, e um programa que não existe. Ele também recusa um programa mais antigo do que o código, porque o commit da etiqueta estaria errado. Quem diz isso é o Bazel, sem compilar nada.
- **O Compose sozinho não a constrói:** sem as etiquetas, o `Dockerfile` para, com o nome do comando.

**O teste é o das outras duas,** com um nome a mais na lista, e as três passaram:

| O que aconteceu | O que o consumer fez | O que o Docker fez |
|---|---|---|
| 3.000 records | Salvou todos, e recusou os que tinha de recusar | |
| `docker stop` | Saiu com código 0, em menos de 5 segundos | Nada |
| Uma senha errada | Saiu com código 0, depois de uma conexão recusada no log do PostgreSQL | Nada |
| `kill -9` no meio de uma parte | Seguiu do offset 1.000, sem perder nem repetir nada | Iniciou de novo, uma vez |

- **É a primeira vez que ele roda como processo 1,** que não recebe um sinal que não pediu. Ele recebe o SIGTERM, porque o lê de um `signalfd`.
- **O programa de dentro** tem o mesmo SHA-256 do que o Bazel fez e da etiqueta. Um teste próprio o tira da imagem e os compara.
- **O CI não constrói nem testa esta imagem,** porque não tem o compilador. Lá os testes são pulados, e o log diz por quê. A imagem só será publicada na Fase 7.

**Visto falhar:** doze mudanças na imagem, uma de cada vez: `restart: always`, `restart: no`, um `shell` em volta do programa, o usuário `root`, uma senha na imagem, uma rede própria, o tópico que não é entregue, outro programa, o SHA-256 de outro arquivo, a etiqueta de outro commit, o `.env` na lista do que o Docker recebe, e o Compose sem o comando. O comando também recusou os cinco casos que tem de recusar.

**Não conferido:** um computador que reinicia de verdade, outra arquitetura além de `amd64`, e a imagem com limites de CPU e de memória, que são do ensaio. As recusas do comando foram vistas à mão, e nenhum teste as tem.

## A imagem com o compilador

28/12/2026, no mini PC. O Rattle não tem binário pronto, e o compilador dele levou horas para ser construído. Por isso quase ninguém conseguia repetir as nossas provas. A imagem da [decisão 63](../adr/0063-an-image-with-the-compiler.pt-BR.md) tem o compilador pronto e tudo o mais que o `scripts/check_rattle.sh` precisa. Esse script não mudou.

**Tudo foi provado do zero dentro dela,** sem nenhuma pasta nem cache do mini PC, e com o comando do README:

| | 12 processos, o padrão aqui | 4 processos |
|---|---|---|
| Resultado | Passou | Passou |
| Tempo, com os downloads | 8 min 26 s | 8 min 31 s |
| Pico de memória, todos os processos | 18,9 GiB | 16,7 GiB |
| Disco, além da imagem | 12 GB | 11,7 GB |

- **O programa é o mesmo.** O `consume` feito lá tem o SHA-256 do que foi feito no mini PC, byte a byte.
- **Tamanho:** 455 MB comprimida e 1,72 GB no disco. A maior camada tem 514 MB no disco.
- **O isolamento do Bazel** é o `processwrapper-sandbox`, sem `--privileged`. É o mesmo do mini PC. Ele dá a cada ação uma pasta própria, mas não corta a rede nem esconde o resto do disco.

**O que foi encontrado:**

- **O `antt` pronto tinha a pasta pessoal de quem o construiu.** O Cargo grava no programa o caminho de cada biblioteca. Por isso o `antt` é refeito dentro do Docker, em uma pasta que não é de ninguém. Nos nossos 200 arquivos `.antt`, os dois deram a mesma saída ou a mesma recusa.
- **Há dois `antt`.** O pronto só confere o formato: nenhuma das 1.932 ações das provas o cita, e o pacote `here` foi provado em uma cópia sem ele. O outro, o Bazel constrói a partir do código do Rattle, e 53 dessas ações o usam. Esse participa das provas.
- **Uma biblioteca foi retirada.** O `serde_core` 1.0.229 saiu do crates.io depois do commit do Rattle. O arquivo de versões ainda o traz, mas o Rattle junta as licenças com um script que não usa esse arquivo, e ele parou. O `Dockerfile` muda uma cópia desse script, que agora olha antes o que o arquivo de versões trouxe.
- **O arquivo de versões só muda no alocador,** que o Rattle troca: o `mimalloc` fica na mesma versão, e saem quatro pacotes que só ele usava. Nenhuma outra versão muda.
- **O nosso teste das imagens era rígido demais:** ele pedia um digest também em uma etapa que parte de outra do mesmo arquivo. Agora não pede, e ainda falha com uma base sem digest.

**Visto falhar:** uma prova errada, outro compilador na hora de rodar, uma mudança sem commit na hora de construir a imagem, e a imagem iniciada sem o projeto.

**Não verificado:** outro computador, um computador com só 16 GB de memória, outra arquitetura e o download do registro, já que a imagem não foi publicada. O CI não a constrói.

## As imagens são públicas

28/12/2026. O mantenedor publicou a imagem com o compilador, e decidiu publicar as dos três consumers no mesmo dia, e não só na Fase 7. Um contêiner na nuvem baixou as quatro sem login, e os digests são os que o mini PC enviou:

| Imagem | Para baixar | SHA-256 |
|---|---|---|
| `tremor-consumer-rattle:phase-5` | 128 kB | `sha256:91ed75808798aee5a346b20768ae7411449196c22434397fbb2c957f7e09980e` |
| `tremor-consumer-go:phase-5` | 10,1 MB | `sha256:c5474d52ed121875dc011f23c876482f90c659a9b3902601670a32ed22ea6ced` |
| `tremor-consumer-python:phase-5` | 68,1 MB | `sha256:bdcc18c40ed1dd1e57b3ef19cf24c6bd43633b7de210b4b1257d6f727352d3a2` |
| `tremor-rattle-compiler:3237c14` | 455 MB | `sha256:d6d72292a6a29a271c6321447b57538633eeccb6dd742ddb68de988ce6195041` |

- **Dados pessoais:** em todas as camadas, etiquetas e históricos das quatro, foram procurados a pasta pessoal, o nome do computador e o email do mantenedor, tokens do GitHub e as senhas dos servidores, pelo nome das variáveis. Nada foi encontrado. Os valores das senhas não foram procurados, já que só o mini PC os tem.
- **A do Rattle rodou em outro computador,** baixada, sem o compilador: um contêiner na nuvem, com um Kafka e um PostgreSQL de verdade. Ela salvou um tópico inteiro, parou com uma senha errada e continuou depois de ser morta no meio de uma parte.
- **O que faltava: as licenças.** As imagens do Go e do Rattle tinham só o programa, que leva código de outros projetos. Essas licenças pedem para ir junto. Agora elas estão em `/licenses`: as do Go e de cada módulo, ou as da biblioteca do Rattle. Um teste novo as procura, e ele falhou com as duas imagens da tabela. A do Python e a do compilador já tinham as delas.
- **As novas têm a tag `v0.3.0-rc.1`,** e passaram pela mesma busca. A do Rattle tem o mesmo programa, byte a byte, e foi de 128 kB para 182 kB, com as licenças. As outras duas têm quase o mesmo tamanho.
- **O CI agora também testa a imagem do Rattle,** como o plano pedia para quando ela fosse pública. Ele a baixa pelo digest, roda os mesmos testes das outras duas e falha se `rattle/` mudou depois do commit da etiqueta dela. Então cada mudança em `rattle/` precisa de uma imagem pública nova. As provas continuam no mini PC.

**Não verificado:** a imagem com o compilador, baixada, em outro computador. As provas dela rodaram no mini PC.

## O catálogo da USGS, em um arquivo

28/12/2026, em um contêiner na nuvem. O [ensaio da Fase 7](../plan.pt-BR.md#um-ensaio-da-fase-7) precisa da mesma carga para os três consumers. O `scripts/capture_catalog.py` baixa o catálogo inteiro, até um dia, para um arquivo fora do Git.

- **Ele guarda o que a USGS respondeu,** e não as nossas mensagens. A única mudança é nas quebras de linha: cada resposta fica em uma linha. Assim, qualquer pessoa pode comparar o arquivo com a origem.
- **Nada fica de fora em silêncio.** A USGS recusa um período com mais de 20.000 eventos, e o script pede as duas metades dele. Cada resposta diz quantos eventos tem, e o script para se vier outro número.
- **Ele continua de onde parou.** Cada resposta é um arquivo até o fim. Depois de um erro ele espera e tenta de novo, até cinco vezes ao todo.

**Um pedaço de verdade,** tudo antes de 1975, levou 45 segundos: 97.246 eventos, 7 MB comprimidos. É o número que a USGS conta para o mesmo período. O leitor do producer aceitou todos: nenhum estava malformado, nenhum ID veio duas vezes, e eles estavam na ordem do tempo. Uma mensagem tem 110 bytes, em média.

**O catálogo inteiro,** até o fim de 27/12/2026, foi baixado no mini PC no dia seguinte: 4.937.093 eventos em 416 respostas, 402.418.555 bytes. A USGS cortou a conexão uma vez, e o script pediu de novo sozinho. O SHA-256 está em [catalog.sha256](../../measurements/catalog.sha256).

**Não verificado:** se outro download dá os mesmos bytes. Não deve dar, porque a USGS muda os seus eventos.

## O programa do ensaio

28/12/2026, em um contêiner na nuvem com 4 núcleos. O `scripts/rehearse.py` faz o [ensaio da Fase 7](../plan.pt-BR.md#um-ensaio-da-fase-7) inteiro com um comando: enche o tópico com o catálogo, roda as três imagens públicas, uma de cada vez, mede e compara as tabelas.

- **Os programas não mudam.** O administrador diz qual schema o `tremor_consumer` usa, com `search_path`, e as migrações vão para o mesmo schema. Cada rodada tem o seu: `go_1`, `python_1` e `rattle_1`.
- **Cada consumer tem dois processadores só para ele:** uma thread de cada um de dois núcleos, e a outra thread desses núcleos fica parada. O Kafka e o PostgreSQL ficam com os outros. Com menos de três núcleos isso não é possível, e os resultados dizem quais foram usados.
- **O PostgreSQL compara as tabelas,** com `EXCEPT ALL`, porque milhões de linhas não cabem na memória do programa.
- **Cada registro do tópico é procurado nas tabelas.** O mantenedor perguntou como uma perda apareceria, e tabelas iguais não bastavam: os três poderiam perder o mesmo registro. Cada registro tem uma hora que diz o seu offset, e as tabelas guardam essa hora. Assim, o PostgreSQL procura cada offset, entre os salvos e os recusados, e cada um tem que estar lá uma vez.
- **As tabelas ficam, com `--keep`,** em um PostgreSQL que é só do ensaio. O mantenedor quer revisar os dados.
- **O que é estranho reprova:** uma linha do log que uma rodada boa não tem, uma contagem diferente da contagem das tabelas, um consumer parado por 2 minutos, ou um código de saída que não é 0.

**O que apareceu enquanto ele era feito:**

| O quê | O que foi feito |
|---|---|
| O Docker contou zero bytes gravados pelo PostgreSQL, que tinha acabado de gravar os seus arquivos. O Docker deste contêiner usa a versão antiga dos grupos de controle do Linux | O programa não começa onde ninguém conta, exceto com `--without-disk` |
| O Docker recusou `-1` como limite de um log, que era para ser sem limite | O limite é 1.000 GB |
| Um consumer junta registros por até 5 segundos, ou 1 MiB ([decisão 19](../adr/0019-checkpoints-that-kafka-waits-for.pt-BR.md)), então a última parte pode esperar registros que nunca vêm | Essa espera conta no tempo total, e os resultados também mostram o valor dela à parte |

**Verificado:** 15.182 eventos reais, tudo antes de 1944, em 25 segundos ao todo. Os três salvaram 11.983 e recusaram 3.199, com tabelas iguais, e a contagem de cada log é a das suas tabelas. Um teste manda um consumer para uma porta onde não há ninguém, e o programa diz o que falta.

**Não verificado:** o catálogo inteiro, o mini PC, e os bytes gravados em disco, que este contêiner não consegue contar. Uma carga tão pequena não diz qual é o mais rápido.

## Um notebook olha para o ensaio de novo

28/12/2026, em um contêiner na nuvem. O mantenedor pediu outro olhar para as tabelas do ensaio, do jeito que conhece do trabalho com dados: primeiro o formato de cada tabela, e depois as linhas lado a lado pela chave de negócio. O [notebooks/rehearsal-phase-5.ipynb](../../notebooks/rehearsal-phase-5.ipynb) faz isso com pandas, e também dá as perdas e os tempos. Ele só lê. Os pacotes dele ficam em um grupo próprio, então os programas e as imagens não os têm.

**Com 97.246 eventos reais,** ele achou o mesmo que o programa: nenhuma diferença nas quatro tabelas, e nenhum registro perdido. Com tabelas que um teste mudou de propósito, ele conta o que falta.

**O que ele mostrou:** os resultados do programa dão a espera antes da última parte, e essa nem sempre é a espera por registros que nunca vêm. A última resposta do Kafka pode ter mais de uma parte, e no de Rattle os 5 segundos ficaram uma parte antes. O notebook dá a maior espera de todas. Ela está no tempo total dos três, até 5 segundos, o que importa em uma rodada de 20 segundos e não em uma de 20 minutos.

**Não verificado:** a memória e o tempo de que ele precisa para os 4.937.093 eventos.

## O ensaio da Fase 7, com o catálogo inteiro

28/12/2026, no mini PC. O mantenedor o executou e depois olhou as tabelas no notebook. **É um ensaio: uma execução de cada um, sempre na mesma ordem. Ele não diz qual é o mais rápido. Os resultados definitivos vêm só na Fase 7.**

### O que ele mostra

**Os três deixaram as mesmas tabelas e não perderam nada.** Eles leram os mesmos 4.937.093 eventos reais, tudo o que a USGS tinha de 1568 até 27/12/2026. Dois programas dizem isso, cada um do seu jeito: o `rehearse.py`, dentro do PostgreSQL, e o [notebook](../../notebooks/rehearsal-phase-5.ipynb), com pandas.

|  | Go | Python | Rattle |
|---|---|---|---|
| Salvos | 4.762.990 | 4.762.990 | 4.762.990 |
| Recusados: sem magnitude | 171.360 | 171.360 | 171.360 |
| Recusados: sem profundidade | 1.948 | 1.948 | 1.948 |
| Recusados: magnitude fora do limite | 795 | 795 | 795 |
| Perdidos ou repetidos | 0 | 0 | 0 |
| Linhas diferentes das do Go |  | 0 | 0 |

Só as horas da gravação ficaram fora da comparação. Nenhuma imagem e nenhum programa precisou mudar durante o ensaio.

### O que ele mediu

|  | Go | Python | Rattle |
|---|---|---|---|
| Tempo total | 18 min 14 s | 18 min 57 s | 19 min 52 s |
| Registros por segundo | 4.513 | 4.343 | 4.144 |
| Tempo de processador do consumer | 44 s | 731 s | 131 s |
| Pico de memória do consumer | 66 MiB | 127 MiB | 28 MiB |
| Tempo de processador do PostgreSQL | 1.071 s | 1.068 s | 1.152 s |
| Escrito no disco pelo PostgreSQL | 24,0 GB | 11,2 GB | 11,3 GB |
| Tempo de um lote: metade leva até, e 99 em 100 até | 222 e 242 ms | 219 e 242 ms | 241 e 267 ms |
| Entre dois lotes, mediana | 1 ms | 12 ms | 1 ms |

**Corrigido em 29/12/2026:** os bytes gravados no disco estão cerca de três vezes maiores do que o real, porque cada gravação foi contada nas três camadas do disco. Os 289 MB abaixo são cerca de 96. As proporções entre as execuções são as que o Docker dá, e o dobro do primeiro a rodar provavelmente também é um erro de conta, como foi, em sua maior parte, nas nove execuções da Fase 7 ([diário](phase-7.pt-BR.md#as-nove-execuções)).

- **O limite é o PostgreSQL.** Ele usou quase um núcleo inteiro nas três execuções, então os tempos totais são próximos: 9% entre o primeiro e o último. A linguagem aparece no processador e na memória do consumer.
- **O tempo de um lote, no log, é só o da gravação.** Ele não tem o tempo de decodificar e de conferir, que é onde o Python demora mais. Para comparar, use os registros por segundo.
- **A velocidade sobe e desce nos mesmos lugares nos três,** então isso vem principalmente dos dados. No ensaio menor, um lote com muitos eventos recusados foi mais rápido: um evento recusado vai para uma tabela pequena, e um bom vai para duas grandes.
- **A memória para de crescer** nos três. A do Rattle para no primeiro minuto.

Os números de cada segundo, os logs inteiros e a máquina estão em `measurements/phase-5/rehearsal/`, como saíram. Alguns programas da área de trabalho estavam abertos durante as execuções.

### Perguntas para a Fase 7

| O que se viu | O que se sabe | O que falta |
|---|---|---|
| O PostgreSQL escreveu o dobro no disco na execução do Go | As tabelas têm o mesmo tamanho, e o registro de mudanças do PostgreSQL também, quase. O excesso segue durante a execução inteira, e não só no começo | A causa. O Go também foi o primeiro a rodar, e só outra ordem separa as duas coisas |
| Um lote do Rattle demora 9% mais, durante a execução inteira | O PostgreSQL usou 80 s a mais de processador. O Rattle envia números inteiros, e o SQL os transforma em decimais ([decisão 56](../adr/0056-the-proof-says-the-commands-the-tables-test-the-sql.pt-BR.md)) | Medir se essa é a causa |
| Um lote do Rattle levou 2,6 s | O PostgreSQL não usou processador por 2 segundos, logo depois de escrever 289 MB em um segundo. Ele esperou o disco | Nada |

**O que ele decide: a Fase 7 usa o catálogo inteiro, sem corte.** Cada execução leva uns 20 minutos, então as nove levam umas 3 horas.

### Quanto custou cada um

O mesmo resultado, com um esforço muito diferente. As linhas são contadas como nas [métricas](../metrics.pt-BR.md), com os comentários e sem os testes.

|  | Programa | Especificação | Prova | Código de fora |
|---|---|---|---|---|
| Python | 1.580 linhas | nenhuma | nenhuma | os clientes do Kafka e do PostgreSQL |
| Go | 2.663 linhas | nenhuma | nenhuma | os clientes do Kafka e do PostgreSQL |
| Rattle | 16.179 linhas | 7.289 linhas | 16.999 linhas | nenhum |

**Corrigido no mesmo dia:** a linha de Go dizia 3.401. Ela contava as 738 linhas de `go/internal/servers`, que só os testes usam.

**A linha de Python é só da pasta dele,** `tremor_consumer`. Ele também usa dois arquivos do producer, com 383 linhas: `message.py`, que lê a mensagem, e `settings.py`. A linha de Go tem o código próprio para os dois. Uma parte do `message.py` só escreve a mensagem, e o consumer não a usa.

**Não é uma comparação de linguagens.** Python e Go usam clientes prontos, e o de Rattle tem os seus, escritos do zero. Uma boa parte da diferença é isso. O que o esforço compra está nas partes provadas, e os diários dizem quais são.

**Não verificado:** o atraso entre o Kafka e a tabela, porque aqui a hora no Kafka é inventada. Isso precisa do producer rodando ao vivo.

## O fim da fase

28/12/2026. A fase foi de 25/12/2026 até este dia. O que o plano pediu, e onde está:

| Pedido | Entregue |
|---|---|
| O consumer em Rattle, como um serviço que sempre exige a senha | `rattle/consumer`, com o caminho do offset provado |
| Os consumers em Python e em Go, para conferi-lo | Os três deixam as mesmas tabelas, também com o catálogo inteiro |
| Um teste de queda | O programa e os servidores mortos, parados e congelados: nada perdido nem repetido |
| Um record sem hora, e quantos eventos por segundo | Os dois acima, nesta página |
| O ensaio da Fase 7 | [Passou](#o-ensaio-da-fase-7-com-o-catálogo-inteiro). A Fase 7 usa o catálogo inteiro |

**A auditoria do fim da fase não achou nenhum defeito nos programas,** e achou duas frases antigas no README: uma dizia que faltavam as imagens e o ensaio, e a outra que o consumer em Rattle só roda onde está o compilador. As duas estão corrigidas. Ela leu o que mudou desde a leitura de antes das imagens, e o centro do consumer em Python. Ela não leu o projeto inteiro de novo.

**Um teste falhou duas vezes no CI, e a causa não está provada.** No `TestKafkaGoesAway`, de Go, o Kafka não voltou, [uma vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52310331833/attempts/1) depois de ser morto e [uma vez](https://github.com/nielsencampos/rattle-streaming-poc/actions/runs/52327688031/attempts/1) depois de ser parado. Nas duas vezes, a segunda execução passou. O Docker ainda pode listar um contêiner como ativo por até uns 160 ms depois do fim dele, e o Compose poderia então deixá-lo como está. Depois da primeira falha nada foi mudado, porque 101 mortes seguidas de um início, aqui, nunca falharam. Depois da segunda, o teste espera até que o Docker não liste mais o contêiner como ativo, e só então o inicia de novo. O `test_outages`, de Python, faz o mesmo e ganhou a mesma espera. A falha nunca apareceu fora do CI, então só as próximas execuções lá podem mostrar que a causa era essa.

**Fica para a Fase 7:** as [três perguntas](#perguntas-para-a-fase-7) do ensaio, e as medidas finais.
