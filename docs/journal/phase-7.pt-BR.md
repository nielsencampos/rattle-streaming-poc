# Diário da Fase 7: entrega

[English](phase-7.md) · **Português (Brasil)** · [Español (Latinoamérica)](phase-7.es-419.md)

O que foi tentado, o que travou e como foi resolvido. Esta fase ainda não está aberta: só o site foi adiantado, para que o diário possa ser lido enquanto o trabalho anda, e algumas anotações para o relatório final ficam guardadas aqui, enquanto estão frescas.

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
> Já tentei duas vezes fazer a pós-graduação em astronomia com o próprio Sérgio Sacani. Ainda não foi, mas a curiosidade ficou, e uma parte dela está aqui.
>
> E ao [U.S. Geological Survey](https://www.usgs.gov/) (USGS), a instituição que me permitiu testar o Kafka. Ela mede os terremotos do mundo inteiro e deixa os números abertos para qualquer pessoa, também para um laboratório como este.
