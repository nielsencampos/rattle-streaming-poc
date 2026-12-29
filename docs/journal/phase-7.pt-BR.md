# Diário da Fase 7: entrega

[English](phase-7.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-7.es-419.md)

O que foi tentado, o que travou e como foi resolvido. O site foi adiantado, para que o diário pudesse ser lido enquanto o trabalho andava, e algumas anotações para o relatório final ficaram guardadas aqui, enquanto estavam frescas. A fase em si [começou](#o-começo-da-fase) em 29/12/2026.

## O site

23/12/2026. Quem faz o trabalho é um assistente de IA.

**O que foi tentado.** O site do Dummy User Manager, só com o que serve aqui, e depois a versão mais nova de cada pacote. Os textos ficam onde estão, e um script monta as páginas ([decisão 9](../adr/0009-a-site-made-from-the-texts-where-they-are.pt-BR.md)).

**O que funcionou de primeira.** Todas as páginas foram montadas e os 18 diagramas foram desenhados, sem mudar nenhum texto.

**O que travou e como foi resolvido.**

- **Um contorno preto em uma página escura.** A cobra perdia a forma, e os riscos do chocalho sumiam. No tema escuro, ela agora tem uma linha branca fina em volta.
- **Duas regras que não cabiam juntas.** A checagem do site tinha que ficar em `scripts/`, e nada em `python/` podia mudar. Mas os testes, a cobertura deles e a lista de pacotes ficam em `python/`. O mantenedor escolheu uma exceção pequena, só para as ferramentas.
- **A cobertura não via linhas que tinham rodado.** O Playwright alterna entre tarefas do jeito dele (greenlets), e a ferramenta que conta as linhas se perdia. Uma configuração avisa que eles existem.
- **Seis falhas de segurança conhecidas.** Todas vinham da `domutils`, que um pacote ainda pede em uma versão antiga. Forçar uma `css-select` mais nova, que usa a corrigida, resolveu todas.

**O que é diferente do Dummy User Manager.** O menu tem o diário perto do topo, uma página sem lugar próprio vai para "Mais", e os avisos do GitHub viram caixas. O site vai ao ar a cada merge, e não a cada versão.

## Anotações para o relatório final

24/12/2026, no meio da Fase 3. Quem escreve é o assistente de IA que planeja e revisa, a partir de uma conversa com o mantenedor. As conclusões serão do próprio mantenedor.

**"O `vibe coding` resolveria esse projeto?"** O mantenedor perguntou se alguém que não conhece Kafka nem PostgreSQL poderia só mandar uma IA fazer, e onde a sua participação estava causando impacto. A resposta do assistente: provavelmente sairia algo que roda, mas não este projeto. Ninguém tentou o outro caminho, então isso é uma opinião, e não um resultado.

O que o mantenedor mudou no meio do trabalho:

| O que foi dito | O que mudou |
|---|---|
| Não fazer tudo em uma sessão | Uma sessão faz o trabalho e outra revisa |
| Ninguém deveria ter que escrever `while true` | A forma inteira da biblioteca do Kafka |
| Salvar por tempo ou por tamanho | Substituiu a ideia do assistente e mostrou a armadilha do `min_bytes` ([decisão 19](../adr/0019-checkpoints-that-kafka-waits-for.pt-BR.md)) |
| Explicar o que cada função recebe e devolve | O código em Rattle pode ser conferido por quem não lê provas |
| Quero comparar quando os dados chegaram | Faltava a hora de chegada nas tabelas, e depois não haveria como recuperá-la |

O que não mudou: as escolhas técnicas pequenas, como códigos de erro, `poll` e SIGPIPE. O mantenedor aprovou o que o assistente recomendou, e o resultado seria quase o mesmo sem essa aprovação.

**"Dá para confiar na IA, sim, até agora."** Esse é o laudo do mantenedor, por enquanto. O assistente acrescenta uma condição: com conferência. Só na Fase 3, a IA escreveu isto com a mesma confiança do resto:

- Uma regra que pararia um cliente saudável no dia em que alguém configurasse uma cota.
- Um primeiro contrato que deixava records sumirem em silêncio.
- Dois testes que passavam sem testar nada.
- Um diário que dizia "poucas linhas" de uma prova com 52. A revisão leu e deixou passar.

**O que cada camada pegou, no pull request 3 da Fase 3:**

| Camada | O que pegou |
|---|---|
| A prova | 46 defeitos plantados de propósito: 37 pela sessão que escreveu o código e 9 pela que revisou |
| Trapacear na especificação | Um cliente que envia para sempre e nunca volta era aceito |
| Quebrar os testes de propósito | Dois testes que não valiam nada |
| O CI | Um script sem teste próprio |
| Uma máquina ocupada | Um teste que media a coisa errada |
| O Linux dando respostas erradas, com o `strace` | Nada desta vez |

A prova diz que o código faz o que está escrito. Alguém ainda teve que notar o que não estava escrito.

**A escolha de Kafka e PostgreSQL.** O mantenedor vê quatro jeitos comuns de mover dados em um sistema: streaming, banco de dados, API, e arquivos ou lotes. Este projeto testa dois deles e não diz nada sobre os outros. Uma API por HTTP seria um teste fraco para o Rattle. Uma frase para o relatório, que o mantenedor pediu para guardar: "Escolhemos os dois cenários em que errar calado custa mais caro."

**Os testes demorados valeram a pena?** No pull request 6 da Fase 3, os testes no CI passaram a levar quase 5 minutos, porque iniciam brokers reais do Kafka e os derrubam. O assistente pretendia questionar esse tempo. Então o caso mais lento falhou e levou a um defeito em um lugar que ninguém estava testando: depois de uma parada limpa do Kafka, o producer do próprio projeto podia ficar mudo até alguém o reiniciar ([diário](phase-3.pt-BR.md)). O mantenedor perguntou se agora o assistente estava convencido. Estava, por três motivos:

- **Repetir também é testar.** O defeito depende de uma corrida. Os 14 casos passaram em duas máquinas, e o CI passou quatro vezes seguidas, com o defeito lá o tempo todo.
- **Uma falha sem causa conhecida não é um "teste instável".** A primeira explicação estava errada, e as duas sessões a tinham aceitado. O diário dizia que a causa não era conhecida, então a segunda falha foi investigada, e não apenas executada de novo.
- **Uma prova e um teste pegam coisas diferentes.** As provas cobrem o código em Rattle. Esse defeito estava em uma biblioteca em C, usada pelo producer, que não tem prova.

O tempo ainda precisa de um limite. Cinco minutos para cada pull request está bom. Vinte fariam as pessoas pular essa etapa.

**"Provado que funciona, não que é à prova de falhas."** O mantenedor disse isso no fim da Fase 3, quando o cliente já tinha lido de um Kafka real que foi parado, morto e limitado. O relatório precisa manter as duas metades. As provas cobrem o que as especificações delas dizem, os testes cobrem o que eles tentaram, e a decisão 22 descreve um caso em que o cliente perde records sem nenhum aviso.

**O que ainda vem,** e pode mudar o laudo: o login do PostgreSQL e um consumer que roda por dias.

## O agradecimento, um rascunho

O mantenedor escolheu a quem agradecer e pediu as palavras ao assistente. Elas podem mudar até o relatório sair, e o que elas dizem sobre ele é conferido de novo antes disso.

> Ao Sérgio Sacani, editor do Space Today, geofísico, professor e um dos grandes divulgadores científicos do Brasil.
>
> Este projeto lê terremotos: a Terra se mexe, alguém mede, e o número atravessa o mundo até chegar a uma tabela. Quem me ensinou a olhar para esse tipo de dado com curiosidade foi gente como ele, que fala de vulcões em Marte, de buracos negros e de inteligência artificial como quem conversa na mesa de casa.
>
> Já comecei duas vezes a pós-graduação em astronomia com o próprio Sérgio Sacani, e ainda não a concluí. Mas a curiosidade ficou, e uma parte dela está aqui.
>
> E ao [U.S. Geological Survey](https://www.usgs.gov/) (USGS), a instituição que me permitiu testar o Kafka. Ela mede os terremotos do mundo inteiro e deixa os números abertos para qualquer pessoa, também para um laboratório como este.

## O começo da fase

29/12/2026, no mini PC. O trabalho é feito por um assistente de IA, com o mantenedor. Antes de qualquer mudança, ele leu o plano, as decisões e os diários, e olhou o estado real: nada aberto no GitHub, o CI verde, e nenhuma imagem, contêiner ou volume no Docker. As seis imagens públicas, dos três consumers e dos três servidores, estão no registro.

**O que o mantenedor decidiu:**

- **Nada que roda muda.** Código, testes e imagens estão congelados ([decisão 73](../adr/0073-nothing-that-runs-changes.pt-BR.md)).
- **Um só PostgreSQL, com um banco e nove `schemas`,** para que as execuções possam ser comparadas.
- **Os servidores MCP não são medidos de novo.** O relatório mostra os resultados do ensaio da Fase 6.
- **O artigo é um arquivo Markdown.** Ele é atualizado e revisado em inglês, e só é traduzido depois disso.
- **As duas revisões em cada pull request,** e não só a auditoria no fim.
- **A última versão é a `v0.5.0`,** `Yes, it was myyyyyyy waaaaaaay!`.

**Onde o plano e o congelamento não combinavam.** O plano pedia um comando para as nove execuções, um notebook com a API da USGS, a leitura e a decodificação medidas à parte, e um artigo em LaTeX. Tudo isso é código novo, então saiu do plano. As nove execuções ficam, com um programa curto fora do repositório.

**O que o assistente tinha proposto, e o mantenedor mudou.** Ele tinha seguido o plano, com um PostgreSQL novo em cada ciclo e três bancos no fim. O mantenedor pediu um só, para comparar. O que se perde é que cada programa seria o primeiro uma vez em um PostgreSQL novo. Agora só o `go_1` é.

**O agradecimento, corrigido.** Até este dia, o rascunho acima dizia que o mantenedor tinha tentado duas vezes fazer a pós-graduação em astronomia. Ele a começou duas vezes, e não a concluiu. Agora o rascunho diz isso.

**Ainda não verificado:** o programa curto das nove execuções não está escrito, e nada foi provado de novo, porque o `rattle/` não mudou.

## O que as revisões acharam

29/12/2026. A `ponytail-review` e a `ponytail-audit` leram o projeto antes do primeiro pull request da fase. Não acharam nenhum dado perdido nem segredo à vista. Os textos foram corrigidos. O que está no código fica só escrito aqui, porque ele está congelado.

**Os bytes gravados no disco foram contados três vezes.** O disco do mini PC tem três camadas: o LVM, a criptografia e o próprio disco. O Linux conta cada gravação em cada uma, e o `scripts/rehearse.py` soma todas. Nos números brutos das seis execuções, mais de 99 em cada 100 valores se dividem exatamente por 3. Então o PostgreSQL gravou cerca de 8,0, 3,7 e 3,8 GB na Fase 5, na ordem Go, Python e Rattle, e cerca de 7,8, 3,8 e 3,8 GB na Fase 6, na ordem Rattle, Python e Go. O primeiro a rodar continua com o dobro. Os arquivos brutos e os notebooks ficam com os números antigos, e ninguém os edita.

**Uma suspeita nova sobre esse dobro, não testada:** as execuções seguintes podem gravar o mesmo tanto, e o Linux pode contar uma parte fora do contêiner, porque o PostgreSQL reinicia antes de cada uma. As nove execuções também vão guardar os bytes que o disco inteiro gravou, para separar uma coisa da outra. O PostgreSQL também reinicia antes da primeira, então isso sozinho não explica.

**O que o programa curto precisa fazer,** porque o `rehearse.py` só faz isso quando roda sozinho: manter o Kafka longe dos processadores do consumer, deixar o PostgreSQL lá no fim, tirar os contêineres depois de um SIGTERM, e recusar uma pasta que já tem resultados. Ele também precisa dar a cada execução o seu próprio nome de schema, porque o `rehearse.py` sempre usa `_1`, e contar cada gravação no disco uma vez só.

## As nove execuções

29/12/2026, no mini PC. O assistente escreveu o programa curto, testou com uma carga pequena e o iniciou. O mantenedor acompanhou as execuções na tela. O [relatório final](../poc-report.pt-BR.md) tem todos os números.

**O que mostra.** Os três deixaram as mesmas tabelas nas nove execuções, sem perder nem repetir nada. Em média, o Go levou 18 min 10 s, o Python 18 min 34 s e o Rattle 19 min 36 s. A ordem das execuções não importou.

**A pergunta do dobro, respondida em parte.** O Docker diz de novo que a primeira execução gravou o dobro. O próprio disco diz que todas gravaram quase o mesmo, de 7,3 a 8,4 GB. Então o dobro estava principalmente na conta. Não se sabe o motivo de o Docker não ver o resto.

**As ideias que caíram.** Todas vieram do mantenedor ou do assistente, olhando as execuções, e os números não concordaram:

- **O Go e o Python estavam empatados.** Com os três ciclos, o Go esteve sempre na frente.
- **O Go não tem lotes lentos no começo.** O mantenedor os viu em `go_3`.
- **A limpeza automática do PostgreSQL faz esses lotes lentos.** Ela também rodou nas execuções que não os tiveram.
- **O começo é mais rápido pelo cache.** Os registros recusados explicam melhor: 67% deles estão no primeiro quinto do catálogo. Ninguém testou isso em separado.

**Erros do assistente.** Ele disse que as tabelas de uma execução ocupam cerca de 1 GB, e elas ocupam 1,77 GB com os índices. Ele contou 250 eventos por dia, a partir do feed de um único dia, e o catálogo tem uns 385 para cada dia de 2026. Os dois foram corrigidos antes do relatório. As decisões [29](../adr/0029-one-command-per-row-in-groups.pt-BR.md), [40](../adr/0040-a-large-response-is-saved-in-parts.pt-BR.md) e [62](../adr/0062-general-plans-for-the-consumers.pt-BR.md) ficam com os 250 do dia em que foram tomadas, e 385 não as mudaria.

**O que as revisões do relatório acharam.** A `ponytail-review` refez todas as contas a partir dos arquivos brutos, e a `ponytail-audit` comparou o relatório com o resto do projeto. Nenhum defeito novo no código. Mas algumas frases diziam mais que os números: que uma execução de cada um basta para ver os 8%, que os decimais eram o único suspeito da demora ao salvar, quando o próprio consumer em Rattle também trabalha mais ali, e que quase todos os registros recusados estão no começo. O relatório agora diz o que se sabe.

**O que o mantenedor decidiu depois de ler a lista.** O plano não diz mais que o relatório está por vir, nem que a primeira execução gravou o dobro. E o relatório tem um lugar próprio no menu do site, e não em "Mais". É uma exceção ao congelamento ([decisão 73](../adr/0073-nothing-that-runs-changes.pt-BR.md)), só para o menu.

**Não conferido:** quanto da demora do Rattle ao salvar vem do PostgreSQL e quanto vem do consumer, a leitura e a decodificação sozinhas, e por que o Rattle usa menos rede. Os dois primeiros pedem código novo, que está congelado.

## O artigo e o fim do projeto

29/12/2026. A fase, e com ela o projeto, termina aqui. O que o plano pedia, e onde está:

| Pedido | Entregue |
|---|---|
| Os três consumers medidos lado a lado | [Nove execuções](#as-nove-execuções), com as mesmas tabelas em todas |
| Um relatório | [O relatório final](../poc-report.pt-BR.md) |
| Um artigo | [O artigo](../poc-article.pt-BR.md), nas três línguas |
| Os READMEs e o site | Dizem que o projeto está completo, e levam ao artigo |
| Uma revisão final do catálogo de dados | [Nada a mudar](../data-model.pt-BR.md): nenhuma tabela ou coluna mudou desde a Fase 6, e os testes comparam cada uma com o texto dela |
| Notas da versão | Para o mantenedor, que publica a `v0.5.0` |

**Quem escreveu o quê no artigo.** O resumo, as seções 1, 2 e 7, e o "Plot twist!" são do mantenedor. O assistente escreveu o resto, e releu essas partes só para ver se tudo se conectava. Encontrou sete frases para corrigir ou completar, e o mantenedor aceitou todas. Outro assistente também leu o rascunho, e dele vieram mais três mudanças.

**Mais uma exceção ao congelamento.** O mantenedor pediu um [notebook](../../notebooks/measurements-phase-7.ipynb) das nove execuções, mais completo que os dos ensaios. Ele só lê. Refaz as tabelas e os gráficos a partir dos números brutos, e as médias são as do relatório. Também compara as nove tabelas fora do PostgreSQL, com um número para cada linha, e procura cada offset do tópico. A [decisão 73](../adr/0073-nothing-that-runs-changes.pt-BR.md) diz isso.

**Pequenas diferenças entre o notebook e o relatório.** Na rede, o notebook dá de 1 a 2 bytes a menos por registro em algumas execuções, já que começa e termina a conta em outras leituras.

**O que as revisões desta mudança acharam.** O mantenedor pediu as duas só sobre o que foi entregue aqui, e não sobre o projeto inteiro de novo. A `ponytail-review` refez as contas a partir dos arquivos brutos, e desenhou os mesmos gráficos, byte a byte. As médias estavam certas, e algumas frases não. O catálogo começa em 1568, e não em 1728, que é o evento mais antigo que foi salvo: o diário da Fase 5 tinha o mesmo erro, e foi corrigido. O tempo para repetir as provas era de antes da Fase 6. O cliente sem brokers foi visto com um Kafka falso, e o texto não dizia isso. A `ponytail-audit` comparou as traduções, e achou lugares em que "testado" ou "provado" tinha mudado.

**Fica como está, com o código congelado:**

- O que a Fase 6 [não corrigiu](phase-6.pt-BR.md#o-fim-da-fase), e os bytes que o `rehearse.py` conta três vezes.
- O GitHub avisa de uma falha no Pillow, uma biblioteca que o Matplotlib traz para os notebooks: uma divisão no `ImageMath` dele pode encerrar o programa. Não havia versão corrigida nesse dia. Nenhum programa ou imagem tem o Pillow, e nada aqui usa o `ImageMath`.

**Não conferido:** nada foi provado de novo nesta fase, já que `rattle/` não mudou. A estimativa de preço do artigo não foi testada na AWS.
